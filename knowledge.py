import re
from pathlib import Path

from rank_bm25 import BM25Okapi

docs = {}
for path in sorted(Path("policies").glob("*.md")):
    raw = path.read_text(encoding="utf-8")
    code = re.search(r"document_id: (\w+)", raw)[1]
    title = re.search(r'title: "(.+)"', raw)[1]
    for section in raw.split("## §")[1:]:
        heading, body = section.strip().split("\n", 1)
        number = heading.split()[0]
        docs[code + number] = dict(
            title=title + " §" + number, heading=heading, body=body
        )


def tokens(q):
    return re.findall("[a-z0-9]+", q.lower())


ids = list(docs)
corpus = [" ".join(d.values()) for d in docs.values()]
index = BM25Okapi([tokens(x) for x in corpus])

import os

encoder = None
if os.getenv("HYBRID", "1") == "1":
    try:
        from vectors import Encoder

        encoder = Encoder(ids, corpus)
    except Exception:
        encoder = None


def search(q):
    scores = index.get_scores(tokens(q))
    cosine = encoder.cosine(q) if encoder else None
    ranks = {}
    for values in (scores, cosine):
        if values is None:
            continue
        for rank, i in enumerate(values.argsort()[::-1], 1):
            if values[i] > 0:
                ranks[i] = ranks.get(i, 0) + 1 / (60 + rank)
    return [
        dict(
            id=ids[i],
            bm25=round(float(scores[i]), 4),
            cosine=round(float(cosine[i]), 4) if cosine is not None else None,
            score=round(float(ranks[i]), 6),
        )
        for i in sorted(ranks, key=ranks.get, reverse=True)[:6]
    ]


def policy(q, hits):
    from claims import words

    topics = [
        ("approval", r"approval|approv\w*|confirmation|double click|twice"),
        ("fraud", r"fraud|holds?|blocked payment"),
        ("warranty", r"warrant\w*|repair\w*|fix|servicing"),
        (
            "shipping",
            r"shipping (?:costs?|fees?|charges?)|shipping.*refund\w*|refund\w*.*shipping",
        ),
        (
            "delivery",
            r"delivery estimate\w*|how long.*(?:ship|deliver)\w*|remote|sla|delivery time|delivery take|arrive|arrival|overdue|tracking|track|eta|when.*deliver\w*",
        ),
        ("cancel", r"cancel\w*|before dispatch"),
        ("escalation", r"escalat\w*|human review|supervisor|talk to a person"),
        (
            "returns",
            r"refund\w*|returns?|restock\w*|fees?|enterprise|premium|standard|send.*back|money back|defect\w*|damag\w*|broken|threshold|waiver|deduct\w*",
        ),
        ("tier", r"tiers?|upgrade\w*"),
    ]
    for topic, pattern in topics:
        if words(q, pattern):
            return topic
    if hits:
        top = max(hits, key=lambda h: h["cosine"] or 0)
        if (top["cosine"] or 0) > 0.55 and words(
            q, "warehouse|withhold|rural|faulty|merchandise|parcel"
        ):
            return {
                "CAN": "cancel",
                "WAR": "warranty",
                "REF": "returns",
                "REG": "delivery",
                "SHP": "delivery",
            }.get(top["id"][:3])


def unsupported(q):
    from claims import words

    # A keyword like "refund" is not evidence that a named product/program
    # is within scope. Ask for human review on unknown policy qualifiers.
    subject = re.search(
        r"\b(?:refund|return|warranty|cancellation)(?: policies| policy| rules)? (?:on|for|of) (?:an? |my |the )?([a-z]+)",
        q,
    )
    if subject and not words(
        subject[1],
        r"ord|order\w*|standard|premium|enterprise|a|an|verified|defective|broken|faulty|damaged|shipping|delivered|this|that|items?|products?|orders?|goods|purchases?|deliveries|domestic|day|late|remote|india|customers?|accounts?|missing|wrong|lost|unverified|cancelled|undispatched|paid|return\w*|refund\w*|changing|change|defects?|damage|my",
    ):
        if words(q, r"polic\w*|rules|can i|how|what|which") and not words(
            q, r"ord[- ]?\d{4}"
        ):
            return True
    return words(
        q,
        r"pick[ -]?up|packaging|packing|labels?|postage|international|overseas|customs|cross.border|dut(y|ies)"
        r"|coupons?|vouchers?|gifts?|loyalty|points?|exchanges?|subscriptions?|bitcoin|crypto|installments?"
        r"|emi|insurance|tax refund|bank|credit card|price match|discounts?|paypal|replacements?|lost password"
        r"|cashback|weather|invoices?|express shipping|weekend delivery|interest|store credit|digital|downloads?"
        r"|hotels?|bookings?|flights?|rentals?|tickets? for|flash sale|sale items?|non.refundable|auction\w*"
        r"|software|e.books?|concerts?|airline\w*|travel insurance|membership\w*|pre.owned|customized|perishable\w*"
        r"|refund\w* (?:will |to )?(?:take|arrive|process\w*|time|credit\w*)|(?:when|how long).*refund\w*.*(?:take|arrive|credit\w*|receive|process\w*)"
        r"|when.*(?:get|receive).*money|how long.*money back|restock.*tax",
    )
