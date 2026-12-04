"""Fictional volunteer brand and its narrow, organization-authored terminology rules."""

from functools import lru_cache
import json
from pathlib import Path
import re

from src.aggregation.aggregator import FilterResult

NGO_PROFILE_ID = "harbor-access-network"
_CONFIG = Path(__file__).with_name("ngo-profile.json")
_QUOTE = re.compile(r'"[^"\n]+"|“[^”\n]+”|‘[^’\n]+’|(?<!\w)\x27[^\x27\n]+\x27(?!\w)')
_REVIEW_CONTEXT = re.compile(
    r"\b(?:said|says|wrote|describes?|self[- ]identif\w*|prefer\w*|quotes?|quoted|feedback|"
    r"legal|law|act|regulat\w*|contract|statut\w*|medical|diagnos\w*|official sign|advocat\w*|term(?:s|inology)?|"
    r"called|identify|identifies|definition|sign reads)\b",
    re.IGNORECASE,
)
_SERVICE_BEFORE = re.compile(r"\b(?:help|welcome|support|assist|serve|for|guide|direct|use|to)\s+$", re.IGNORECASE)
_LOCATION_AFTER = re.compile(r"^\s+(?:is available|is located|is beside)\b", re.IGNORECASE)


@lru_cache(maxsize=1)
def ngo_profile():
    data = json.loads(_CONFIG.read_text(encoding="utf-8"))
    if data["id"] != NGO_PROFILE_ID or data["fictional"] is not True:
        raise ValueError("Expected the fictional NGO profile.")
    return data


def ngo_guidelines():
    profile = ngo_profile()
    terms = " ".join(rule["guideline"] for rule in profile["terminology"])
    return " ".join((profile["tone"], "Themes: " + "; ".join(profile["themes"]) + ".",
                     *profile["meaning_preservation"], terms))


def _automatic_allowed(text, start, end, rule):
    # Quotes, attribution, and identity/legal terms require a human decision.
    if _QUOTE.search(text) or _REVIEW_CONTEXT.search(text):
        return False
    if not any(re.search(r"\b" + re.escape(cue) + r"s?\b", text, re.IGNORECASE)
               for cue in rule["context_cues"]):
        return False
    return bool(_SERVICE_BEFORE.search(text[:start]) or (
        rule["discouraged"] == "handicapped parking" and _LOCATION_AFTER.match(text[end:])
    ))


def terminology_result(text, doc, matches, rules):
    by_term = {rule["discouraged"].casefold(): rule for rule in rules}
    edits = []
    for first, last in sorted(set(matches)):
        start = doc[first].idx
        end = doc[last - 1].idx + len(doc[last - 1])
        original = text[start:end]
        rule = by_term[" ".join(original.casefold().split())]
        preferred = rule["preferred"]
        if original.isupper():
            preferred = preferred.upper()
        elif original[0].isupper():
            preferred = preferred[0].upper() + preferred[1:]
        edits.append({
            "start": start, "end": end, "original": original, "replacement": preferred,
            "guideline": rule["guideline"],
            "automatic": _automatic_allowed(text, start, end, rule),
        })
    reason = "Organization-specific terminology needs attention." if edits else ""
    return FilterResult("rule", bool(edits), reason, {
        "rule_count": len(rules), "matched_phrases": [row["original"] for row in edits],
        "terminology_edits": edits,
    })


def apply_terminology(text, edits):
    result = text
    for edit in reversed(edits):
        result = result[:edit["start"]] + edit["replacement"] + result[edit["end"]:]
    return result


def quoted_wording_preserved(original, candidate):
    return _QUOTE.findall(original) == _QUOTE.findall(candidate)
