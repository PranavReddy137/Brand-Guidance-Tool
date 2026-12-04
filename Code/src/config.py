"""Local model identifiers and the active synthetic profile."""

from pathlib import Path

CODE_DIR = Path(__file__).resolve().parents[1]
EXAMPLE_DOCS_DIR = CODE_DIR / "example_docs"
MINED_RULES_PATH = CODE_DIR / "output" / "mined_rules.json"
SYNTHETIC_RULES_PATH = CODE_DIR / "output" / "synthetic_rules.json"

PROFILE_ID = "cedar-tool-library"
PROFILE_NAME = "Cedar Tool Library (synthetic)"
PROFILE_GUIDELINES = (
    "Use a courteous, plain-language voice for a fictional community tool-lending workshop. "
    "Stay on topic: tool loans, returns, workshop equipment, and responsible use. "
    "Preserve relevant deadlines and facts supplied in the draft. Never make up new facts. "
    "Avoid the phrases ASAP, no exceptions, and guaranteed injury-free."
)

BGE_MODEL_NAME = "BAAI/bge-small-en-v1.5"
EMBEDDING_DIM = 384
CONTEXT_THRESHOLD = 0.65
TONE_MODEL_NAME = "cross-encoder/nli-deberta-v3-small"
TONE_THRESHOLD = 0.35
TONE_LABELS = {
    "target": "an unconstructive attack, partisan insult, sarcastic statement, or abusive accusation",
    "voice": "an urgent, firm, or passionate policy opinion, constructive critique, or authentic grievance",
}
DEFAULT_MAX_ATTEMPTS = 4
MAX_CORRECTION_ATTEMPTS = 4
MAX_TEXT_LENGTH = 1500
