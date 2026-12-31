import json
import secrets
import time

from database import db, read, save
from rules import (
    Check,
    Execute,
    Outcome,
    ToolError,
    cash,
    check_eligibility,
    decide,
    Lookup,
    lookup_order,
)

sleep = time.sleep


def proposal(state, decision, reason, order=None):
    state["pending"] = dict(
        approval_id=secrets.token_hex(16),
        idempotency_key=secrets.token_hex(16),
        expires=time.time() + 600,
        reason=reason,
        order=order.model_dump() if order else None,
        decision=decision.model_dump(),
    )


def validate(state, x):
    p = state["pending"]
    if not p or any(p[k] != v for k, v in x.model_dump().items()):
        raise ToolError("stale")
    if p["expires"] < time.time():
        raise ToolError("expired")
    return p


def cancel(s, x):
    with db(True) as c:
        state, _ = read(c, s)
        validate(state, x)
        if c.execute(
            "select 1 from operations where aid=?", (x.approval_id,)
        ).fetchone():
            raise ToolError("busy")
        state.update(pending=None, intent="", reason="", oid="", example=None)
        state.pop("previous_reason", None)
        state["history"].append(
            dict(text="Cancelled. No payout or ticket created.", refs=[])
        )
        save(c, s, state)


def execute_refund(s: str, x: Execute, fault=None) -> Outcome:
    started = time.perf_counter()
    aid = x.approval_id
    with db(True) as c:
        op = c.execute(
            "select * from operations where s=? and aid=?", (s, aid)
        ).fetchone()
        if op:
            if op["token"] != x.idempotency_key:
                raise ToolError("stale")
            if op["result"]:
                return Outcome.model_validate_json(op["result"])
        else:
            state, _ = read(c, s)
            p = validate(state, x)
            d = p["decision"]
            oid = p["order"]["oid"] if p["order"] else ""
            plan = json.dumps(p)
            if d["action"] == "review":
                c.execute("insert into tickets values(?,?,?)", (s, aid, plan))
                result = Outcome(
                    status="ticket",
                    reference=aid,
                    events=["Ticket recorded"],
                    message=f"Ticket {aid[:10]} created for {d['route']}.",
                )
                c.execute(
                    "insert into operations values(?,?,?,?,?,?,?,?)",
                    (
                        s,
                        oid,
                        aid,
                        x.idempotency_key,
                        plan,
                        "ticket",
                        result.model_dump_json(),
                        "",
                    ),
                )
                record(c, s, state, result, p, started)
                return result
            req = Check(order_id=oid, reason=p["reason"])
            if (
                lookup_order(c, s, req).model_dump() != p["order"]
                or check_eligibility(c, s, req).model_dump() != d
            ):
                raise ToolError("stale")
            scenario = fault or (
                "timeout" if state["chaos"] and oid == "ORD-1050" else "ok"
            )
            c.execute(
                "insert into operations values(?,?,?,?,?,?,null,?)",
                (s, oid, aid, x.idempotency_key, plan, "reserved", scenario),
            )
    return resume(s, aid)


def record(c, s, state, result, p, started, details=None):
    if state["pending"] and state["pending"]["approval_id"] == p["approval_id"]:
        state.update(pending=None, intent="", reason="")
        if result.status in ("unknown", "review"):
            from rules import Decision

            proposal(
                state,
                Decision(
                    action="review",
                    route="payments",
                    message=result.message,
                    evidence=["CAN2.2", "ESC2.1", "ESC1.2"],
                ),
                result.message,
                lookup_order(
                    c, s, Check(order_id=p["order"]["oid"], reason=result.message)
                ),
            )
    state["history"].append(
        dict(
            text=result.message,
            refs=p["decision"]["evidence"],
            events=result.events,
            status=result.status,
            trace=(details or [])
            + [
                dict(
                    tool="create_ticket"
                    if result.status == "ticket"
                    else "execute_refund",
                    inputs={
                        "approval_id": "[redacted]",
                        "idempotency_key": "[redacted]",
                    },
                    outputs=result.model_dump(exclude={"reference"}),
                    ms=round((time.perf_counter() - started) * 1000, 2),
                )
            ],
        )
    )
    save(c, s, state)


def resume(s, aid):
    started = time.perf_counter()
    ref = "pay-" + aid
    events = []
    details = []
    checkpoint = started

    def mark(name, status):
        nonlocal checkpoint
        now = time.perf_counter()
        details.append(
            dict(
                tool=name,
                inputs={"order_id": oid},
                outputs={"status": status},
                ms=round(1000 * (now - checkpoint), 2),
            )
        )
        checkpoint = now

    with db(True) as c:
        op = c.execute(
            "select * from operations where s=? and aid=?", (s, aid)
        ).fetchone()
        if op["result"]:
            return Outcome.model_validate_json(op["result"])
        p = json.loads(op["plan"])
        oid = op["oid"]
        amount = p["decision"]["amount"]
        shipping = p["decision"]["action"] == "cancel"
        fault = op["fault"]
        if op["phase"] == "reserved":
            # A reservation can survive a worker restart. Recheck the approved
            # snapshot before starting any new side effect, excluding our own phase.
            current = lookup_order(c, s, Lookup(order_id=oid)).model_copy(
                update={"phase": None}
            )
            accepted = c.execute(
                "select 1 from provider where reference=?", (ref,)
            ).fetchone()
            if not accepted and (
                current.model_dump() != p["order"]
                or decide(current, p["reason"]).model_dump() != p["decision"]
            ):
                result = Outcome(
                    status="review",
                    message=f"{oid} · Order changed. Execution blocked, no payment requested. Review required.",
                    reference=ref,
                    events=["Approval terms changed after reservation"],
                )
                c.execute(
                    "update operations set phase='review',result=? where aid=?",
                    (result.model_dump_json(), aid),
                )
                record(c, s, read(c, s)[0], result, p, started)
                return result
        if shipping and op["phase"] == "reserved":
            changed = c.execute(
                """update shipments set status='cancelled' where s=? and oid=?
                and status='awaiting dispatch' and dispatched is null and delivered is null""",
                (s, oid),
            ).rowcount
            if not changed:
                result = Outcome(
                    status="review",
                    message=f"{oid} · Shipment changed. Cancellation blocked, no payment requested. Review required.",
                    reference=ref,
                    events=["Carrier handoff check failed"],
                )
                c.execute(
                    "update operations set phase='review',result=? where aid=?",
                    (result.model_dump_json(), aid),
                )
                record(c, s, read(c, s)[0], result, p, started)
                return result
            c.execute("update operations set phase='cancelled' where aid=?", (aid,))
        if shipping:
            events.append("Shipment cancellation committed")
    if shipping:
        mark("shipment", "cancelled")
    # A separate provider commit survives a lost response or worker restart.
    with db() as c:
        already = c.execute(
            "select 1 from provider where reference=?", (ref,)
        ).fetchone()
    if already:
        events.append("Existing provider payment found on resume")
        mark("provider_lookup", "found")
    elif fault in ("ok", "timeout"):
        with db(True) as c:
            c.execute("insert or ignore into provider values(?,?)", (ref, amount))
        mark("provider_request", "timeout" if fault == "timeout" else "accepted")
        if fault == "timeout":
            events.append("Payment response timed out · reconciling by reference")
    else:
        for attempt in range(3):
            events.append(
                f"{'Status unknown' if fault == 'unknown' else 'Payment declined'} · attempt {attempt + 1}"
            )
            if attempt < 2:
                sleep(0.1 * 2**attempt)
            mark(
                "provider_status" if fault == "unknown" else "provider_request",
                events[-1],
            )
    with db(True) as c:
        existing = c.execute(
            "select result from operations where aid=?", (aid,)
        ).fetchone()[0]
        if existing:
            return Outcome.model_validate_json(existing)
        paid = c.execute(
            "select amount from provider where reference=?", (ref,)
        ).fetchone()
        mark(
            "reconcile_reference",
            "matched" if paid and paid[0] == amount else "unconfirmed",
        )
        if paid and paid[0] == amount:
            c.execute("insert into refunds values(?,?,?,?)", (s, oid, amount, ref))
            status = "paid"
            events.append("Provider matched · one ledger entry")
            msg = f"{oid} · {cash(amount)} refunded to original payment source. Reference {ref[:14]}."
        elif fault == "unknown" or paid:
            status = "unknown"
            msg = f"{oid} · Payment unknown. Payout and restoration blocked pending review."
        else:
            safe = (
                not shipping
                or c.execute(
                    """update shipments set status='awaiting dispatch'
                where s=? and oid=? and status='cancelled' and dispatched is null and delivered is null""",
                    (s, oid),
                ).rowcount
            )
            status = "failed" if safe else "review"
            msg = (
                oid
                + " · Payment failed. "
                + (
                    "Shipment restored."
                    if shipping and safe
                    else "Unsafe to restore. Review required."
                    if not safe
                    else "No refund issued."
                )
            )
        result = Outcome(status=status, message=msg, reference=ref, events=events)
        c.execute(
            "update operations set phase=?,result=? where aid=?",
            (status, result.model_dump_json(), aid),
        )
        record(c, s, read(c, s)[0], result, p, started, details)
        return result
