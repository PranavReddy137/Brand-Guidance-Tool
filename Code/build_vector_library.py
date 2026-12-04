"""Build just the explicitly synthetic reference library with the cached BGE model.

"""

import argparse
import json

import numpy as np

from src.config import EXAMPLE_DOCS_DIR, PROFILE_ID
from src.filters.context_filter import REFERENCE_DIR, load_embedding_model, normalize_vectors
from src.ingestion.sentence_segmenter import segment_text
from src.ngo_profile import NGO_PROFILE_ID


def build(profile=PROFILE_ID):
    reference_file = EXAMPLE_DOCS_DIR / profile / "references.txt"
    sentences = segment_text(reference_file.read_text(encoding="utf-8"))
    metadata = [
        {"source_document": reference_file.name, "original_index": index, "text": sentence.text}
        for index, sentence in enumerate(sentences)
    ]
    vectors = load_embedding_model().encode([row["text"] for row in metadata], convert_to_numpy=True)
    normalize_vectors(vectors)
    np.save(REFERENCE_DIR / f"{profile}_vectors.npy", vectors, allow_pickle=False)
    (REFERENCE_DIR / f"{profile}_metadata.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Generated {len(vectors)} synthetic embeddings with {vectors.shape[1]} dimensions.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=[PROFILE_ID, NGO_PROFILE_ID], default=PROFILE_ID)
    build(parser.parse_args().profile)
