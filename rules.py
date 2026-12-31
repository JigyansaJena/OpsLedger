from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from claims import cancellation_request, classify, normalize, withdraw
from database import DAY, QUERY


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Lookup(Strict):
    order_id: str = Field(pattern=r"^ORD-\d{4}$")


class Check(Lookup):
    reason: str = Field(min_length=1, max_length=800)


class Execute(Strict):
    approval_id: str
    idempotency_key: str


class Order(Strict):
    oid: str
    item: str
    price: int
    shipping: int
    paid: int
    defect: int
    hold: int
    warranty: int
    field: str
    note: str
    tier: str
    region: str
    status: str
    delivered: str | None
    dispatched: str | None
    zone: str
    amount: int | None
    phase: str | None
    kind: str | None = None
    reported: str | None = None


class Claim(Strict):
    text: str
    refs: list[str]


def claim(text, refs):
    return Claim(text=text, refs=refs.split())


class Decision(Strict):
    action: Literal["refund", "cancel", "blocked", "review"]
    message: str
    evidence: list[str]
    claims: list[Claim] = Field(default_factory=list)
    fee: int = 0
    amount: int = 0
    route: str = "general support"


class Outcome(Strict):
    status: Literal["paid", "failed", "review", "unknown", "ticket"]
    message: str
    reference: str
    events: list[str]


class ToolError(Exception):
    def __init__(
        self,
        code: Literal[
            "missing", "stale", "expired", "busy", "unavailable", "step_limit"
        ],
    ):
        self.code = code
        super().__init__(code)


def lookup_order(c, s, x: Lookup) -> Order:
    row = c.execute(QUERY + " and o.oid=?", (s, x.order_id)).fetchone()
    if not row:
        raise ToolError("missing")
    return Order(**dict(row))


def cash(n):
    return f"₹{n // 100:,}.{n % 100:02}"


def check_eligibility(c, s, x: Check, today=DAY, *, preview=False) -> Decision:
    return decide(lookup_order(c, s, x), x.reason, today, preview=preview)


def return_limit(tier):
    return 45 if tier == "Enterprise" else 30


def fee_threshold(tier, delivery):
    return 21 if tier == "Premium" and delivery >= date(2026, 12, 1) else 14


def delivery_estimate(o, today=DAY):
    refs = ["SHP1.2", "REG1.1"]
    try:
        dispatched = date.fromisoformat(o.dispatched or "")
        days = {"standard": 5, "remote": 8}[o.zone]
        due = dispatched + timedelta(days=days)
        if dispatched > today or o.delivered:
            raise ValueError()
    except (ValueError, KeyError, OverflowError):
        return Decision(
            action="review",
            route="logistics",
            message="I don't know the delivery estimate. Check the dispatch date and zone.",
            evidence=refs + ["ESC1.1"],
        )
    late = today > due
    return Decision(
        action="review" if late else "blocked",
        route="logistics",
        message=f"{o.zone.title()} service estimates {days} calendar days from dispatch, by {due}."
        + (
            " This parcel is overdue. I can request a logistics investigation."
            if late
            else " The estimate has not passed."
        ),
        evidence=refs,
    )


def warranty_check(o, today=DAY):
    """Only trusted inspection records establish the cause and report date."""
    if o.warranty == 0:
        return claim("This order has no warranty coverage.", "WAR1.1")
    if o.warranty != 1 or o.status != "delivered":
        return claim("Coverage or delivery needs verification.", "WAR1.1")
    if o.defect != 1 or not o.kind:
        return claim(
            "A verified manufacturing defect is required. Request inspection through product support.",
            "WAR1.1 WAR1.2 DEF1.1",
        )
    if o.kind != "manufacturing":
        return claim(
            "The recorded defect is outside manufacturing coverage.", "WAR1.1 WAR1.2"
        )
    try:
        delivered = date.fromisoformat(o.delivered or "")
        reported = date.fromisoformat(o.reported or "")
        if not date.fromisoformat(o.dispatched or "") <= delivered <= reported <= today:
            raise ValueError()
    except ValueError:
        return claim(
            "Product support must verify the delivery and report dates.",
            "WAR1.1 ESC1.1",
        )
    age = (reported - delivered).days
    if age > 365:
        return claim(
            f"Reported on day {age}, outside the 365-day coverage period.", "WAR1.1"
        )
    return claim(
        f"Verified manufacturing defect reported on day {age}. Eligible for repair assessment only.",
        "WAR1.1 WAR2.1",
    )


def decide(o, reason, today=DAY, *, preview=False):
    def stop(msg, refs, route=""):
        return Decision(
            action="review" if route else "blocked",
            message=msg,
            evidence=refs.split(),
            route=route or "general support",
        )

    if o.amount is not None:
        return stop("Already refunded. Another payout is blocked.", "FRD1.1")
    if o.phase:
        return stop(
            "Payment operation " + o.phase + ". Further payouts blocked.",
            "FRD1.1 CAN2.2",
            "payments",
        )
    if o.hold:
        return stop("Fraud hold blocks automatic refunds.", "FRD1.1", "fraud review")
    if o.paid != o.price + o.shipping or o.price <= 0 or o.shipping < 0:
        return stop("Payment mismatch.", "REF3.1 FRD1.1", "payments")
    if o.tier not in ("Standard", "Premium", "Enterprise") or o.zone not in (
        "standard",
        "remote",
    ):
        return stop(
            "I don't know the applicable terms.", "TIER1.1 REG2.1", "general support"
        )
    if withdraw(normalize(reason), False):
        return stop("Request withdrawn. No changes authorized.", "REF3.3")
    kind = classify(reason)
    if kind == "dispute":
        return stop(
            "Disputed delivery requires investigation. No refund can be issued before review.",
            "SHP2.2",
            "logistics",
        )
    if o.status == "awaiting dispatch" and not o.dispatched and not o.delivered:
        if kind == "defect":
            return stop(
                "A reported defect conflicts with the shipment status. Inspection required.",
                "DEF1.1 SHP1.1",
                "product support",
            )
        if kind != "routine" and not cancellation_request(reason) and not preview:
            return stop(
                "I don't know the requested cancellation terms. Please confirm the reason.",
                "ESC1.1",
                "general support",
            )
        return Decision(
            action="cancel",
            amount=o.paid,
            evidence="SHP1.1 CAN1.1 CAN1.2 CAN2.1 CAN2.2".split(),
            claims=[
                claim("Cancel before dispatch.", "SHP1.1 CAN1.1"),
                claim(
                    f"Item {cash(o.price)} + shipping {cash(o.shipping)}. No fee. Refund {cash(o.paid)}.",
                    "CAN1.2",
                ),
            ],
            message=f"Cancel before dispatch. Item {cash(o.price)} + shipping {cash(o.shipping)}. No fee. Refund {cash(o.paid)}.",
        )
    if o.status == "in transit":
        return stop(
            "In transit. No cancellation or delivered return. Tracking available via logistics.",
            "SHP1.1 SHP1.2",
            "logistics",
        )
    try:
        age = (today - date.fromisoformat(o.delivered or "")).days
        valid = (
            o.status == "delivered"
            and age >= 0
            and date.fromisoformat(o.dispatched or "")
            <= date.fromisoformat(o.delivered)
        )
    except ValueError:
        valid = False
    if not valid:
        return stop("I don't know the delivery date reliably.", "REF1.1", "logistics")
    enterprise = o.tier == "Enterprise"
    limit = return_limit(o.tier)
    refs = "REF1.1 REF2.1" + (" TIER4.2" if enterprise else "")
    intro = f"{o.tier} · day {age} of {limit}."
    if age > limit:
        expired = intro + " Return expired."
        if kind != "defect":
            return stop(expired, refs, "general support")
        warranty = warranty_check(o, today)
        lines = [claim(expired, refs + " DEF2.2"), warranty]
        if not o.defect and "DEF1.1" not in warranty.refs:
            lines.append(claim("The reported defect requires inspection.", "DEF1.1"))
        return Decision(
            action="review",
            route="product support",
            claims=lines,
            message=" ".join(line.text for line in lines),
            evidence=[k for line in lines for k in line.refs],
        )
    if kind == "defect" and not o.defect:
        return stop(
            "Defect unverified. Inspection required.", "DEF1.1", "product support"
        )
    if kind == "unclear" and not preview:
        return stop(
            "I don't know which return rule applies to that reason. Please clarify or request human review.",
            "ESC1.1",
            "general support",
        )
    if o.defect not in (0, 1):
        return stop(
            "Inspection status needs verification.", "DEF1.1", "product support"
        )
    window = claim(intro, refs)
    fee_refs = "REF3.2"
    threshold = fee_threshold(o.tier, date.fromisoformat(o.delivered))
    if o.tier == "Premium":
        if threshold == 21:
            fee_refs += " ADD1.1"
        else:
            fee_refs += " ADD1.2"
    if enterprise:
        fee_refs += " TIER4.3"
    if o.defect:
        fee_refs += " DEF2.1"
    fee = (
        (o.price + 5) // 10
        if age > threshold and not enterprise and not o.defect
        else 0
    )
    why = (
        "Verified defect waiver"
        if o.defect
        else "Enterprise waiver"
        if enterprise
        else f"10% after day {threshold}"
    )
    return Decision(
        action="refund",
        evidence=refs.split() + ["REF3.1", "SHP2.1"] + fee_refs.split() + ["REF3.3"],
        claims=[
            window,
            claim(why + ".", fee_refs),
            claim(
                f"Item {cash(o.price)} − fee {cash(fee)} = refund {cash(o.price - fee)}. Shipping excluded.",
                "REF3.1 SHP2.1",
            ),
        ],
        fee=fee,
        amount=o.price - fee,
        message=f"{intro} {why}. Item {cash(o.price)} − fee {cash(fee)} = refund {cash(o.price - fee)}. Shipping excluded.",
    )
