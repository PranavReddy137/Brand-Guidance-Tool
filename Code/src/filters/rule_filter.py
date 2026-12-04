"""Deterministic, case-insensitive style rules using spaCy PhraseMatcher."""

from functools import lru_cache
import json
from pathlib import Path

import spacy
from spacy.matcher import PhraseMatcher

from src.aggregation.aggregator import FilterResult
from src.config import SYNTHETIC_RULES_PATH
from src.ngo_profile import NGO_PROFILE_ID, ngo_profile, terminology_result


@lru_cache(maxsize=1)
def _load_language():
    return spacy.load("en_core_web_sm", disable=["ner", "parser"])


class RuleFilter:
    def __init__(self, profile: str, rules_path=SYNTHETIC_RULES_PATH):
        self._terminology = ngo_profile()["terminology"] if profile == NGO_PROFILE_ID else None
        if self._terminology is not None:
            phrases = [rule["discouraged"] for rule in self._terminology]
        else:
            rules = json.loads(Path(rules_path).read_text(encoding="utf-8"))
            phrases = rules.get(profile) if isinstance(rules, dict) else None
        if not isinstance(phrases, list) or any(
            not isinstance(phrase, str) or not phrase.strip() for phrase in phrases
        ):
            raise ValueError("Missing or invalid rules for this profile.")
        self._nlp = _load_language()
        self._matcher = PhraseMatcher(self._nlp.vocab, attr="LOWER")
        self._rule_count = len(phrases)
        if phrases:
            self._matcher.add("STYLE_RULE", [self._nlp.make_doc(phrase) for phrase in phrases])

    def analyze(self, text: str) -> FilterResult:
        doc = self._nlp.make_doc(text)
        spans = [(start, end) for _, start, end in self._matcher(doc)] if self._rule_count else []
        if self._terminology is not None:
            return terminology_result(text, doc, spans, self._terminology)
        matches = [doc[start:end].text for start, end in spans]
        return FilterResult(
            "rule", bool(matches),
            f"Prohibited phrase: {', '.join(matches)}" if matches else "",
            {"rule_count": self._rule_count, "matched_phrases": matches},
        )
