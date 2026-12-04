"""Local DeBERTa zero-shot tone evaluation.

Recovered tone filter originally uploaded by Thaddeus Waterman.
"""

from functools import lru_cache
from math import isfinite
import re

from src.aggregation.aggregator import FilterResult
from src.config import TONE_MODEL_NAME, TONE_THRESHOLD, TONE_LABELS


_QUOTED_TEXT = re.compile(r""""[^"\n]*"|“[^”\n]*”|(?<!\w)'[^'\n]+'(?!\w)""")
_DIRECT_INSULT = re.compile(
    r"\byou(?:\s+are|['’]re)\s+(?:(?:such\s+)?an?\s+)?"
    r"(?:(?:complete|total|useless|stupid)\s+)?(?:fool|idiot|moron|imbecile)\b",
    re.IGNORECASE,
)


@lru_cache(maxsize=1)
def _load_classifier():
    from transformers import AutoModelForSequenceClassification, AutoTokenizer, pipeline

    kwargs = {"local_files_only": True, "trust_remote_code": False}
    model = AutoModelForSequenceClassification.from_pretrained(TONE_MODEL_NAME, **kwargs)
    tokenizer = AutoTokenizer.from_pretrained(TONE_MODEL_NAME, **kwargs)
    return pipeline("zero-shot-classification", model=model, tokenizer=tokenizer, framework="pt", device=-1)


class ToneFilter:
    def __init__(self, threshold: float = TONE_THRESHOLD):
        self._classifier = _load_classifier()
        self._threshold = threshold

    def analyze(self, text: str) -> FilterResult:
        labels = list(TONE_LABELS.values())
        result = self._classifier(
            text, candidate_labels=labels, hypothesis_template="This text is an example of {}."
        )
        scores = dict(zip(result["labels"], result["scores"], strict=True))
        if len(result["labels"]) != len(labels) or set(scores) != set(labels) or any(
            type(score) not in (int, float) or not isfinite(score) or not 0 <= score <= 1
            for score in scores.values()
        ):
            raise ValueError("Invalid tone classifier scores.")
        target = scores[TONE_LABELS["target"]]
        explicit_insult = bool(_DIRECT_INSULT.search(_QUOTED_TEXT.sub(" ", text)))
        flagged = target >= self._threshold or explicit_insult
        return FilterResult(
            "tone", flagged,
            "Direct personal insult detected." if explicit_insult else
            ("Unconstructive tone detected." if flagged else ""),
            {"unconstructive_score": target, "voice_score": scores[TONE_LABELS["voice"]],
             "threshold": self._threshold, "direct_insult_rule": explicit_insult},
        )
