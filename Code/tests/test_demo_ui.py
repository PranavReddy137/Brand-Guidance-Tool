from ui_app import PRESETS, local_analyze_compliance

from src.config import PROFILE_ID
from src.ngo_profile import NGO_PROFILE_ID
from test_audit_lifecycle import audit, candidate  # Existing deterministic audit fixture.


def test_preset_is_editable_input_and_pass_uses_live_audit_result(audit):
    text = PRESETS["Draft follows the guidelines"]
    summary, details, _, trace = local_analyze_compliance(text, NGO_PROFILE_ID)
    assert trace["original_text"] == text
    assert trace["metrics"]["llm"]["attempted"] == 0
    assert "Draft Passed" in summary["value"]
    assert "No changes are suggested" in summary["value"]
    assert "LLM calls" not in summary["value"]
    assert not details["visible"]


def test_exhausted_result_shows_attempts_and_never_labels_candidate_suggestion(audit):
    checks, client = audit
    text = "Return the drill ASAP."
    checks["rule"].failures[text] = "flag"
    client.responses = [candidate(text)] * 4
    summary, details, _, trace = local_analyze_compliance(text, PROFILE_ID)
    assert trace["sentences_list"][0]["correction_status"] == "exhausted"
    assert trace["metrics"]["llm"]["retries"] == 3
    assert "Review Required" in summary["value"]
    assert "No validated suggestion is available" in details["value"]
    assert "Attempt 4" not in details["value"]
    assert 'class="suggested"' not in details["value"]
