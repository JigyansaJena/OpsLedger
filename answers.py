"""Read-only policy examples. Never issue proposals from hypothetical facts."""

import re
from datetime import date, datetime, timedelta

from claims import classify, words
from database import DAY
from knowledge import docs
from rules import Order, claim, fee_threshold, return_limit, warranty_check

DATE_PATTERN = (
    r"\b(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2} [a-z]{3,9} \d{4}|[a-z]{3,9} \d{1,2},? \d{4})\b"
)


def parse_date(raw):
    for fmt in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y", "%B %d %Y", "%b %d %Y"):
        try:
            return datetime.strptime(raw.replace(",", ""), fmt).date()
        except ValueError:
            continue
    raise ValueError("Unknown date")


def example_context(q, previous):
    """Keep dated examples separate from real orders. Never infer delivery from purchase."""
    tiers = set(re.findall(r"\b(enterprise|premium|standard)\b", q))
    tier = (
        next(iter(tiers)).title()
        if len(tiers) == 1
        else None
        if tiers
        else previous.get("tier")
    )
    facts = {}
    start = 0
    for match in re.finditer(DATE_PATTERN, q):
        before = q[start : match.start()]
        start = match.end()
        labels = re.findall(
            r"\b(purchas\w*|bought|ordered|placed|deliver\w*|received|arrived|assess\w*|return\w*|request\w*|as of|fee)\b",
            before,
        )
        role = labels[-1] if labels else ""
        if role.startswith(("purchas", "bought", "ordered", "placed")):
            field = "purchase"
        elif role.startswith(("deliver", "received", "arrived")) or (
            not role and previous.get("needs_delivery")
        ):
            field = "delivered"
        else:
            field = "assessment"
        if field in facts:
            raise ValueError()
        facts[field] = parse_date(match[0])
    purchase = words(q, r"purchas\w*|bought|ordered|placed")
    if previous.get("purchase") and not purchase:
        facts["purchase"] = date.fromisoformat(previous["purchase"])
    # Relative purchase and delivery dates can be given together, in either order.
    for match in re.finditer(r"\b(\d+) days? ago\b", q):
        labels = re.findall(
            r"\b(purchas\w*|bought|ordered|placed|delivered|received|arrived)\b",
            q[: match.start()],
        )
        if labels:
            field = (
                "delivered"
                if labels[-1] in ("delivered", "received", "arrived")
                else "purchase"
            )
            if field in facts or int(match[1]) > 36500:
                raise ValueError()
            facts[field] = DAY - timedelta(days=int(match[1]))
    q = re.sub(r"\b\d+ days? ago\b", "", q) if facts else q
    relative = re.search(r"\b(?:day\s*(\d+)|(\d+)[ -]days?)\b", q)
    age = int(relative[1] or relative[2]) if relative else None
    if purchase and relative and not words(q, "delivery|delivered|received"):
        age = None
    delivered = facts.get("delivered")
    if not delivered and previous.get("delivered") and not purchase:
        delivered = date.fromisoformat(previous["delivered"])
    assessment = facts.get("assessment")
    if not assessment and previous.get("assessment"):
        assessment = date.fromisoformat(previous["assessment"])
    if delivered:
        if delivered < date(2026, 1, 1) or facts.get("purchase", delivered) > delivered:
            raise ValueError()
        actual = ((assessment or DAY) - delivered).days
        if actual < 0 or (assessment and age is not None and age != actual):
            raise ValueError()
        if age is None:
            age = actual
    missing = not delivered and (
        purchase or bool(facts) or previous.get("needs_delivery", False)
    )
    if not missing and age is None:
        age = previous.get("age")
    return dict(
        purchase=facts["purchase"].isoformat() if facts.get("purchase") else None,
        tier=tier,
        age=age,
        delivered=delivered.isoformat() if delivered else None,
        assessment=assessment.isoformat() if assessment else None,
        needs_delivery=missing
        or (tier == "Premium" and not delivered and age is not None and 14 < age <= 21),
    )


def overview():
    return [
        claim(
            "Count from delivery as day zero. Standard and Premium returns run through day 30 inclusive.",
            "REF1.1 REF2.1 TIER4.1",
        ),
        claim(
            "Standard has no fee through day 14. From day 15 the fee is 10% of the paid item amount, rounded half up to the nearest paise.",
            "REF3.2 REF3.1",
        ),
        claim(
            "Premium deliveries from 1 December 2026 have no fee through day 21 and pay 10% from day 22. Earlier deliveries keep the Standard fee schedule.",
            "ADD1.1 ADD1.2",
        ),
        claim(
            "Enterprise replaces the standard limit with day 45 inclusive and waives the entire fee.",
            "TIER4.2 TIER4.3",
        ),
        claim(
            "Verified defects or damage waive the fee within the window only. Unverified claims require inspection.",
            "DEF1.1 DEF2.1 DEF2.2",
        ),
        claim(
            "Separate outbound shipping stays excluded. Remote service and delays do not change return terms.",
            "SHP2.1 REG1.2",
        ),
        claim(
            "Use the tier at purchase. Prior refunds, unresolved payments and holds block payout. Human approval is required.",
            "TIER1.1 FRD1.1 REF3.3",
        ),
    ]


def terms(q, context=None):
    context = context or {}
    try:
        facts = context if context.get("oid") else example_context(q, context)
        delivery = (
            date.fromisoformat(facts["delivered"]) if facts.get("delivered") else None
        )
    except ValueError:
        return []
    if facts.get("needs_delivery") and facts.get("age") is None:
        return [
            claim(
                "What was the delivery date? The return clock starts at delivery. A purchase date alone cannot determine the fee.",
                "REF1.1 ADD1.1",
            )
        ]
    tier = facts.get("tier")
    age = facts.get("age")
    if age is None and delivery:
        age = (DAY - delivery).days
    if (
        age is None
        and not tier
        and words(q, r"windows?|fees?|returns?|refund\w*|restock\w*")
        and not words(q, r"defect\w*|damage\w*|broken|faulty")
    ):
        return overview()
    verified = (
        words(q, r"verified|confirmed|inspected")
        and words(q, r"defect\w*|damage\w*|broken")
        and not words(q, "not verified|unverified|not confirmed|not inspected")
    )
    defect = classify(q) == "defect"
    if context.get("oid"):
        verified = bool(context.get("defect"))
    lines = []
    enterprise = tier == "Enterprise"
    limit = return_limit(tier)
    show_window = (
        age is not None
        or words(q, "windows?|eligibility")
        or not words(q, "fee[s]?|restock\\w*|threshold|deduction|charge[s]?")
    )
    if show_window:
        if age is not None:
            if tier is None and 30 < age <= 45:
                lines.append(
                    claim(
                        f"On day {age}, only Enterprise is within the return window (45 days versus 30 for Standard and Premium).",
                        "REF1.1 REF2.1 TIER4.2",
                    )
                )
                return lines
            answer = "Yes" if age <= limit else "No"
            lead = (
                ""
                if words(q, r"fees?|restocking|charges?")
                else f"{answer} for the return window, assuming other checks pass. "
            )
            window = (
                lead
                + f"Day {age} is "
                + ("within" if age <= limit else "outside")
                + f" the {limit}-day limit."
            )
            if enterprise:
                window += " Enterprise replaces the 30-day limit."
            lines.append(
                claim(window, "REF1.1 REF2.1" + (" TIER4.2" if enterprise else ""))
            )
            if age > limit and not defect:
                return lines
            if age > limit:
                return lines + [
                    claim("A defect does not reopen the return window.", "DEF2.2")
                ]
        else:
            lines.append(
                claim(
                    "The standard return window ends on day 30 inclusive, counted from delivery.",
                    "REF1.1 REF2.1",
                )
            )
            if enterprise or not tier:
                lines.append(
                    claim(
                        "Enterprise extends this through day 45 inclusive.", "TIER4.2"
                    )
                )
    if defect and not verified:
        return lines + [
            claim(
                "A reported defect needs trusted inspection. Only verified defects qualify for the defect fee waiver.",
                "DEF1.1 DEF2.1 REF3.2",
            )
        ]
    if verified or enterprise:
        why = "Verified defects" if verified else "Enterprise returns"
        lines.append(
            claim(
                f"No fee applies on an eligible return. {why} qualify for a full fee waiver.",
                "REF3.2 " + ("DEF2.1" if verified else "TIER4.3"),
            )
        )
        return lines
    lines.append(
        claim(
            "The standard fee is zero through day 14, then 10% of the paid item amount.",
            "REF3.2",
        )
    )
    if tier == "Premium" and not delivery:
        lines.append(
            claim(
                "For Premium deliveries from 1 December 2026, no fee applies through day 21. Earlier deliveries keep day 14.",
                "ADD1.1 ADD1.2",
            )
        )
        if age is not None and 14 < age <= 21:
            lines[-1].text += " What was the delivery date?"
            return lines
    if tier == "Premium" and delivery:
        threshold = fee_threshold(tier, delivery)
        lines.append(
            claim(
                f"Premium delivery on {delivery} uses day {threshold} as the last fee-free day.",
                "ADD1.1" if threshold == 21 else "ADD1.2",
            )
        )
    if tier is None:
        lines.extend(
            [
                claim(
                    "Premium deliveries from 1 December 2026 pay no fee through day 21.",
                    "ADD1.1",
                ),
                claim(
                    "Enterprise and verified defects pay no fee on eligible returns.",
                    "TIER4.3 DEF2.1",
                ),
            ]
        )
    elif age is not None:
        free = age <= fee_threshold(tier, delivery or DAY)
        lines.append(
            claim(
                f"On day {age}, "
                + (
                    "no fee applies."
                    if free
                    else "the fee is 10% unless a waiver applies."
                ),
                "REF3.2"
                + (
                    " ADD1.1"
                    if tier == "Premium" and delivery and delivery >= date(2026, 12, 1)
                    else " ADD1.2"
                    if tier == "Premium" and delivery
                    else ""
                )
                + (" DEF2.1" if not free else ""),
            )
        )
    # Keep a daily conclusion next to the rule that establishes it.
    if (
        age is not None
        and tier
        and len(lines) >= 2
        and lines[-1].text.startswith("On day")
    ):
        result = lines.pop()
        lines[-1].text += " " + result.text
        lines[-1].refs = list(dict.fromkeys(lines[-1].refs + result.refs))
    return lines


def explain(q, topic, context=None):
    if topic == "returns":
        return terms(q, context)
    # For single-topic questions use the actual indexed section, including exceptions.
    keys = {
        "approval": "REF3.3 FRD1.2",
        "shipping": "SHP2.1 CAN1.2",
        "delivery": "SHP1.2 REG1.1",
        "warranty": "WAR1.1 WAR1.2 WAR2.1",
        "cancel": "CAN1.1 CAN1.2 SHP1.1",
        "fraud": "FRD1.1 ESC1.2",
        "escalation": "ESC1.2 ESC2.2",
        "tier": "TIER1.1 TIER4.1 TIER4.2 TIER4.3",
    }.get(topic, "")
    lines = [claim(docs[k]["body"], k) for k in keys.split()]
    if topic == "warranty" and context and context.get("oid"):
        return [warranty_check(Order(**context))]
    return lines
