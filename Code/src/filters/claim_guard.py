"""Conservatively compare protected claims in the source and its rewrite."""

from collections import Counter
import re

from src.aggregation.aggregator import FilterResult

_SMALL_NUMBERS = """
zero one two three four five six seven eight nine ten eleven twelve
thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty
""".split()
_NUMBER_VALUES = {word: str(value) for value, word in enumerate(_SMALL_NUMBERS)}
_NUMBER_VALUES.update(zip("thirty forty fifty sixty seventy eighty ninety hundred thousand million".split(),
                          ("30", "40", "50", "60", "70", "80", "90", "100", "1000", "1000000")))
_NUMBER = "|".join(_NUMBER_VALUES)
_QUANTITIES = re.compile(
    rf"(?<!\w)(?P<value>\d[\d,]*(?:\.\d+)?|{_NUMBER})(?!\w)"
    r"(?:\s*(?P<unit>%|percent\b)|\s+(?P<object>"
    r"drills?|saws?|tools?|gloves?|safety glasses|hours?|minutes?|days?|weeks?|members?|sets?|pairs?"
    r")\b)?", re.IGNORECASE,
)
_WEEKDAY = "Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|tomorrow|today|tonight"
_MONTH = "January|February|March|April|May|June|July|August|September|October|November|December"
_DATES = re.compile(
    rf"\b(?:(?P<qualifier>no later than|by|before|after|on|until|from)\s+)?"
    rf"(?P<date>(?:{_WEEKDAY})\b|(?:{_MONTH})\s+\d{{1,2}}\b|"
    r"\d{4}-\d{2}-\d{2}\b|\d{1,2}/\d{1,2}(?:/\d{2,4})?\b|"
    r"\d{1,2}:\d{2}(?:\s*[ap]\.?m\.?)?)", re.IGNORECASE,
)
_MONEY = re.compile(r"[$£€]\s*\d[\d,]*(?:\.\d+)?")
_POLICY = re.compile(
    r"\b(?:polic(?:y|ies)|loan agreements?|terms and conditions|guarantee(?:d|s)?|promis(?:e[ds]?|ing)|"
    r"commit(?:s|ted|ment|ments)?|eligib(?:le|ility)|ineligible|require(?:d|s)?|"
    r"mandatory|entitled|official|only|unless|no exceptions?|without exceptions?|always|never|"
    r"cannot|can't|won't|mustn't|don't|doesn't|not)\b", re.IGNORECASE,
)
_POLICY_EQUIVALENTS = {
    "policies": "policy", "no exception": "without exception", "no exceptions": "without exception",
    "without exceptions": "without exception", "guaranteed": "guarantee", "guarantees": "guarantee",
    "required": "require", "requires": "require", "mandatory": "require",
    "can't": "cannot",
}
_COMMITMENTS = re.compile(
    r"\b(?P<modal>will|shall|must|may|can|cannot|can't|won't|should)\s+"
    r"(?:(?:please|kindly|also|still|definitely)\s+)?(?P<negated>not\s+)?(?P<action>\w+)",
    re.IGNORECASE,
)
_NAMES = re.compile(
    r"\b(?:[A-Z][a-z]+(?:[ -][A-Z][a-z]+)+|[A-Z]{2,}(?:-?\d+)?|"
    r"(?<=[a-z] )[A-Z][a-z]+|^[A-Z][a-z]+(?=\s+(?:will|shall|must|has|"
    r"returned|borrowed|brought|said|told|reported|confirmed|requested|approved|denied)\b))\b"
)
_NON_NAMES = re.compile(rf"^(?:{_WEEKDAY}|{_MONTH}|ASAP)$", re.IGNORECASE)
_INITIAL_VERBS = {"Ask", "Call", "Contact", "Email", "Meet", "Notify", "Tell", "Visit"}


def _quantities(text):
    return Counter(
        (
            _NUMBER_VALUES.get(match["value"].lower(), match["value"].replace(",", "")),
            "%" if match["unit"] else (match["object"] or "").lower().rstrip("s"),
        )
        for match in _QUANTITIES.finditer(text)
    )


def _dates(text):
    return Counter(
        ("by" if match["qualifier"] == "no later than" else match["qualifier"] or "",
         " ".join(match["date"].split()))
        for match in _DATES.finditer(text.lower())
    )


def _names(text):
    names = Counter()
    for match in _NAMES.finditer(text):
        name = match.group()
        first, separator, rest = name.partition(" ")
        if match.start() == 0 and separator and first in _INITIAL_VERBS:
            name = rest
        if not _NON_NAMES.fullmatch(name):
            names[name.lower()] += 1
    return names


def _policy(text):
    normalized = text.lower().replace("’", "'")
    markers = Counter(_POLICY_EQUIVALENTS.get(word, word) for word in _POLICY.findall(normalized))
    commitments = Counter(
        (_POLICY_EQUIVALENTS.get(match["modal"], match["modal"]), bool(match["negated"]), match["action"])
        for match in _COMMITMENTS.finditer(normalized)
    )
    return markers, commitments


def check_claims(source: str, candidate: str) -> FilterResult:
    """Flag changes to recognizable anchors for human review."""
    changes = [
        label for label, extract in (
            ("quantities", _quantities),
            ("dates or deadlines", _dates),
            ("monetary amounts", lambda text: Counter(_MONEY.findall(text.replace(" ", "")))),
            ("names or identifiers", _names),
            ("policies, commitments, or restrictions", _policy),
        )
        if extract(source) != extract(candidate)
    ]
    reason = "Review changes to " + ", ".join(changes) + "." if changes else ""
    return FilterResult("claims", bool(changes), reason, {"changes": changes})
