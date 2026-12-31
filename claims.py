"""Classify the entire reason. A positive match for a routine return is required."""

import re
import unicodedata


SPELLINGS = {
    "plz": "please",
    "pls": "please",
    "refnd": "refund",
    "refun": "refund",
    "retrun": "return",
    "retun": "return",
    "cancle": "cancel",
    "recieve": "receive",
    "recieved": "received",
    "arrvied": "arrived",
    "damged": "damaged",
    "defctive": "defective",
    "brokn": "broken",
    "dont": "don't",
    "didnt": "didn't",
    "doesnt": "doesn't",
    "hasnt": "hasn't",
    "havent": "haven't",
    "isnt": "isn't",
    "wasnt": "wasn't",
    "wont": "won't",
    "cant": "can't",
    "wanna": "want to",
    "idk": "unclear",
}


def normalize(text):
    q = unicodedata.normalize("NFKC", text).lower().replace("’", "'")
    q = re.sub(r"\b[a-z]+\b", lambda m: SPELLINGS.get(m[0], m[0]), q)
    q = re.sub(r"\b(i|we)'d\b", r"\1 would", q)
    q = re.sub(r"\bit's\b", "it is", q)
    q = re.sub(r"\bany more\b", "anymore", q)
    q = re.sub(r"\b(can't|cannot)\b", "can not", q)
    q = re.sub(r"\bwon't\b", "will not", q)
    q = re.sub(r"n't\b", " not", q)
    return " ".join(q.split())


def words(q, pattern):
    return bool(re.search(r"\b(?:" + pattern + r")\b", q))


def without_id(q):
    return re.sub(r"\b(?:ord[- ]?|order\s*#?\s*)?\d{4}\b", " ", q)


# Normalize affirmative requests for a financial outcome before checking receipt.
# Require both the request construction and a money object. In particular, leave
# "didn't get my order" and all other clauses intact for the dispute check.
REFUND_REQUEST = re.compile(
    r"\b(?:(?:can|could|may|might) (?:i|we)|(?:would like|want|wish) to) "
    r"(?:please )?(?:get|receive|have) "
    r"(?:(?:(?:my|our|the|some) )?money back|(?:(?:a|my|our|the) )?refund)\b"
)
# Strip only neutral introductory language when checking for unknown details.
PURCHASE_CONTEXT = re.compile(
    r"\b(?:recently )?(?:bought|purchased|ordered) "
    r"(?:something|(?:(?:a|an|the|this|my) )?(?:item|product|order))"
    r"(?: from (?:your|the) (?:online )?(?:store|shop|website))?(?: recently)?\b"
)


DISPUTE = (
    r"(?:never|not|yet to|failed to|unable to|still waiting to)\b.{0,40}"
    r"\b(?:receiv\w*|reciev\w*|got(?:ten)?|get|arriv\w*|deliver\w*|reach\w*|came|come|show\w*|turn\w* up|find|see|handed|dropped off|made it)"
    r"|(?:never|not) here|(?:is|are) missing|missing|undelivered|non[- ]?receipt|no delivery"
    r"|(?:parcel|package|shipment|order|delivery|item)\b.{0,25}\b(?:lost|gone|stolen|nowhere)"
    r"|(?:lost|stolen) (?:parcel|package|shipment|order|delivery|item)"
    r"|(?:marked|says|shows?|marked as) delivered\b.{0,40}\b(?:but|nothing|no|not)"
    r"|(?:wrong|another|different) (?:address|door|house)|disput\w*|empty (?:box|parcel|package)"
    r"|still waiting for|nothing (?:came|arrived)|where is my (?:package|parcel)"
)
DEFECT = (
    r"defect\w*|broken|broke|damag\w*|fault\w*|crack\w*|smash\w*|shatter\w*|dent\w*"
    r"|malfunction\w*|dead|died|ruined|scratched|leak\w*|unusable|torn|fried|busted"
    r"|(?:stopped|quit|not|never|no longer|failed to|fails to|unable to|doesnt|wont|isnt|keeps)\b"
    r".{0,25}\b(?:work\w*|function\w*|power\w*|start\w*|turn\w* on|switch\w* on|charg\w*|boot\w*|respond\w*|freez\w*|crash\w*|shut\w* down|cut\w* out)"
    r"|gave out|fell apart|out of order|not as described"
)
ROUTINE = (
    r"chang(?:e|ed|ing) (?:my |our |of )?mind|(?:no longer|do not|don'?t|did not) (?:want|need|like|fit)"
    r"|(?:no longer|do not) (?:have a use for|wish to keep)|no use for|second thoughts|buyer.s remorse"
    r"|unwanted|duplicate|wrong (?:size|colour|color|item|model)|too (?:small|large|big|tight|loose)"
    r"|(?:does|did|will) not fit|ordered (?:by mistake|twice|accidentally)|by mistake|regret (?:it|buying)"
)
# Only strip neutral request language after establishing a specific reason.
FILLER = (
    r"i|we|my|our|me|us|the|a|an|this|that|it|is|was|have|has|had|would|could|can|you"
    r"|like|want|need|to|for|on|of|as|because|since|just|simply|please|actually|instead|sorry"
    r"|and|but|with|now|check|request|requesting|issue|give|start|process|return|refund|send|back|money"
    r"|about keeping|keep|really|after all|any longer|so|anyway|any more|back|thanks|anymore"
    r"|item|order|product|purchase|size|reason|bought|received|got|ordered|in|anymore|now"
)


def classify(text):
    q = REFUND_REQUEST.sub("refund", normalize(text))
    if words(q, DISPUTE):
        return "dispute"
    # A negation applies only to its immediate object, never to another clause.
    q = re.sub(
        r"\b(?:not|no|without) (?:a |any )?(?:defects?|defective|broken|damage[d]?|faulty)\b",
        " ",
        q,
    )
    if words(q, DEFECT):
        return "defect"
    if words(
        q,
        r"(?:not|never) (?:really )?(?:chang\w*|regret|unwanted|too|wrong)|not (?:a )?duplicate",
    ):
        return "unclear"
    if words(q, ROUTINE):
        q = re.sub(
            r"\b(?:meant|mean|use|switch to|make that|correct (?:order|id) is)\s+(?=(?:ord[- ]?|order\s*)?\d{4}\b)",
            " ",
            q,
        )
        rest = re.sub(r"^(?:hey|hello|hi)\b", " ", without_id(q))
        rest = PURCHASE_CONTEXT.sub(" ", rest)
        rest = re.sub(r"\b(?:" + ROUTINE + r")\b", " ", rest)
        rest = re.sub(r"\b(?:" + FILLER + r")\b", " ", rest)
        if not re.search(r"\w", rest):
            return "routine"
    return "unclear"


def cancellation_request(text):
    """Only neutral cancellation instructions can authorize a shipment change."""
    q = without_id(normalize(text))
    if not words(q, "cancel"):
        return False
    allowed = r"cancel|and|refund|before|dispatch|please|order|my|the|this|it|i|want|would|like|to|can|could|you|me|for|now"
    return not re.search(r"\w", re.sub(r"\b(?:" + allowed + r")\b", " ", q))


def withdraw(q, active):
    if words(
        q,
        r"keep (?:it|the (?:product|item|order)) after all|i(?: will|.ll) keep it|no refund (?:please|needed)|never ?mind|forget (?:it|that)|withdraw|abort|scratch that|call (?:it|this) off",
    ):
        return True
    if words(
        q,
        r"(?:do not|never|no longer) (?:(?:want|need|wish|intend) to )?(?:pay|refund|proceed|go ahead|cancel|return)"
        r"|(?:do not|no longer) (?:want|need|require) (?:(?:a|the|this|my|our|it) )?(?:refund(?:ed)?|return(?:ed)?|cancellation|cancelled|money back)",
    ):
        return True
    if not words(q, r"stop|cancel|drop|discard|revoke|decline|disregard"):
        return False
    if words(q, r"request|proposal|ticket|approval|cancel (?:the |my )?refund"):
        return True
    if words(
        q, r"cancel(?: and)? (?:my |the )?order|before dispatch|shipment"
    ) or re.search(r"\bord[- ]?\d{4}\b", q):
        return False
    if words(q, r"how|what|can i|policy|when") and not words(q, r"request|proposal"):
        return False
    return (
        active
        or words(q, r"refund")
        or q.strip(" .!") in ("cancel", "stop", "stop please", "please stop")
    )
