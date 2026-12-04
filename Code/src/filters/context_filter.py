"""Compare BGE embeddings to the three closest examples in a reference library.

"""

from functools import lru_cache
import json
from pathlib import Path

import numpy as np

from src.aggregation.aggregator import FilterResult
from src.config import BGE_MODEL_NAME, CONTEXT_THRESHOLD, EMBEDDING_DIM, PROFILE_ID

from src.ngo_profile import NGO_PROFILE_ID

REFERENCE_DIR = Path(__file__).resolve().parent


@lru_cache(maxsize=1)
def load_embedding_model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(BGE_MODEL_NAME, local_files_only=True, trust_remote_code=False)


def normalize_vectors(vectors):
    if (
        vectors.ndim != 2
        or vectors.shape[1] != EMBEDDING_DIM
        or not len(vectors)
        or vectors.dtype.kind != "f"
        or not np.isfinite(vectors).all()
    ):
        raise ValueError("Invalid embedding matrix.")
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    if not np.isfinite(norms).all() or (norms <= 0).any():
        raise ValueError("Invalid embedding norm.")
    return vectors / norms


class ContextFilter:
    def __init__(self, profile=PROFILE_ID, reference_dir=REFERENCE_DIR):
        if profile not in {PROFILE_ID, NGO_PROFILE_ID}:
            raise ValueError("Unknown reference profile.")
        vectors = np.load(reference_dir / f"{profile}_vectors.npy", allow_pickle=False)
        metadata = json.loads((reference_dir / f"{profile}_metadata.json").read_text(encoding="utf-8"))
        self._vectors = normalize_vectors(vectors)
        if (
            not isinstance(metadata, list)
            or len(metadata) != len(vectors)
            or any(
                not isinstance(row, dict)
                or type(row.get("original_index")) is not int
                or row["original_index"] != index
                or not isinstance(row.get("text"), str)
                or not row["text"].strip()
                or not isinstance(row.get("source_document"), str)
                or not row["source_document"].strip()
                for index, row in enumerate(metadata)
            )
        ):
            raise ValueError("Invalid reference metadata.")
        self._model = load_embedding_model()

    def analyze(self, text: str) -> FilterResult:
        vector = normalize_vectors(self._model.encode([text], convert_to_numpy=True))[0]
        scores = self._vectors @ vector
        count = min(3, len(scores))
        score = float(np.mean(np.partition(scores, -count)[-count:]))
        flagged = score < CONTEXT_THRESHOLD
        return FilterResult(
            "context", flagged,
            "Text falls below the reference alignment threshold." if flagged else "",
            {"similarity": score, "threshold": CONTEXT_THRESHOLD},
        )
