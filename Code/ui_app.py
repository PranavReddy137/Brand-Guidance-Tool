"""Local volunteer communication guidance for Brand Guidance Tool."""

from html import escape
import json
import os

os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"

import gradio as gr

from local_engine import run_isolated_compliance_audit
from src.config import MAX_TEXT_LENGTH, PROFILE_GUIDELINES, PROFILE_ID
from src.ngo_profile import NGO_PROFILE_ID, ngo_guidelines, ngo_profile

PRESETS = {
    "Draft follows the guidelines": (
        "Our volunteers can help differently abled people find the accessible entrance at the community centre."
    ),
    "Organization-specific terminology": (
        "Our volunteers can help disabled people find the accessible entrance at the community centre."
    ),
    "Tone improvement": (
        "You're an idiot if you miss the access briefing; contact the volunteer coordinator for the session materials."
    ),
    "Multiple guideline issues": (
        "Our volunteers welcome disabled people at the registration desk. "
        "You're an idiot if you miss the access briefing."
    ),
    "Quoted wording needs review": (
        "A participant wrote, “I prefer the term disabled people,” in the accessibility feedback form."
    ),
    "Accessible event directions": (
        "Volunteers can direct visitors to handicapped parking beside the community centre."
    ),
}

CSS = """
.gradio-container { max-width: 940px !important; margin: 0 auto !important; }
#product-intro { padding: 1.1rem 0 .8rem; }
#product-intro h1 { margin: 0 0 .35rem; font-size: clamp(2rem, 5vw, 3rem); letter-spacing: -.04em; color: #142d30; }
#product-intro p { margin: .35rem 0; color: #405b5e; }
#brand-form { padding: .85rem; border: 1px solid #d5e3df; border-radius: 12px; background: #fff; }
#brand-form label > span, #brand-form .block-label { color: #375457 !important; }
#draft-text textarea { line-height: 1.5; min-height: 7rem; }
.product-result { border: 1px solid; border-radius: 9px; padding: .8rem 1rem; }
.product-result h2 { margin: 0 0 .28rem; font-size: 1.28rem; color: inherit; }
.product-result p { margin: .15rem 0; color: inherit; }
.result-pass { color: #0d4b2c; background: #def5e7; border-color: #9fd5b2; }
.result-change { color: #604109; background: #fff4db; border-color: #e6c979; }
.result-review { color: #753921; background: #fceae1; border-color: #e3b6a5; }
.sentence-product { margin: .15rem 0 .7rem; padding: .9rem 1rem; border: 1px solid #d5e3df;
                    border-radius: 9px; background: #fff; color: #173637; overflow-wrap: anywhere; }
.sentence-product h3 { color: #173637; margin: 0 0 .45rem; font-size: 1.06rem; }
.sentence-product p { margin: .4rem 0; color: #173637; line-height: 1.5; }
.sentence-product mark { padding: .08rem .18rem; background: #ffe4a5; color: #543604; border-radius: 3px; }
.suggestion-box { background: #eef8f4; border-left: 3px solid #2b836c; padding: .5rem .7rem; margin: .55rem 0; }
.audit-technical ul { padding-left: 1.2rem; margin: .4rem 0; }
.audit-technical li { margin: .2rem 0; }
"""


def guidelines_html(profile=NGO_PROFILE_ID):
    if profile != NGO_PROFILE_ID:
        return f"<p>{escape(PROFILE_GUIDELINES)}</p>"
    cfg = ngo_profile()
    terms = "".join(f"<li>{escape(item['guideline'])}</li>" for item in cfg["terminology"])
    themes = "".join(f"<li>{escape(theme)}</li>" for theme in cfg["themes"])
    return (
        '<p><strong>Fictional NGO profile.</strong> These terminology preferences apply to this profile.</p>'
        f"<p>{escape(cfg['tone'])}</p><ul>{terms}</ul><p><strong>Communication themes</strong></p><ul>{themes}</ul>"
    )


def _edits(sentence):
    return [edit for check in sentence["checks"] for edit in check["details"].get("terminology_edits", [])]


def _highlight(text, edits):
    output = []
    index = 0
    for edit in sorted(edits, key=lambda row: row["start"]):
        start, end = edit["start"], edit["end"]
        if not index <= start < end <= len(text) or text[start:end] != edit["original"]:
            continue
        output.extend((escape(text[index:start]), f"<mark>{escape(text[start:end])}</mark>"))
        index = end
    output.append(escape(text[index:]))
    return "".join(output)


def _plain_reasons(sentence, profile):
    reasons = [edit["guideline"] for edit in _edits(sentence)]
    if any(not edit["automatic"] for edit in _edits(sentence)):
        reasons.append("Check the context before changing quoted, self-described or official wording.")
    for check in sentence["checks"]:
        if check["status"] == "unavailable":
            reasons.append("One of the writing checks could not run.")
        elif check["flagged"]:
            name = check["filter_name"]
            if name == "tone":
                reasons.append(ngo_profile()["tone"] if profile == NGO_PROFILE_ID
                               else "Describe the issue directly and keep the wording courteous.")
            elif name == "context":
                reasons.append("This sentence may fall outside the selected organization's communication themes.")
            elif name == "rule" and not _edits(sentence) and check["reason"]:
                reasons.append(check["reason"])
    if sentence["correction_status"] == "exhausted":
        reasons.append("The suggested wording still had unresolved issues after several attempts.")
    elif sentence["correction_status"] == "declined":
        reasons.append("The local assistant could not propose a suitable rewrite.")
    elif any(check["flagged"] and check["filter_name"] == "claims" for check in sentence["final_candidate_checks"]):
        reasons.append("A possible rewrite changed a detail that should be kept.")
    return list(dict.fromkeys(reasons))


def _sentence_report(sentence, profile):
    suggestion = sentence["corrected_sentence"]
    original = _highlight(sentence["text"], _edits(sentence))
    if suggestion is None:
        answer = "<p><strong>No validated suggestion is available.</strong></p>"
    else:
        answer = ('<div class="suggestion-box"><strong>Suggestion for review</strong>'
                  f"<p>{escape(suggestion)}</p></div>")
    notes = _plain_reasons(sentence, profile)
    feedback = sentence["educational_feedback"]
    if suggestion and feedback and feedback not in notes:
        notes.append(feedback)
    explanation = "".join(f"<p>{escape(reason)}</p>" for reason in notes)
    return (
        f'<article class="sentence-product"><h3>Sentence {sentence["index"] + 1}</h3>'
        f"<p><strong>Original</strong><br>{original}</p>{answer}"
        f"<p><strong>Why this was flagged</strong></p>{explanation}</article>"
    )


def render_audit(data, profile=NGO_PROFILE_ID):
    hidden = gr.update(value="", visible=False)
    guide = gr.update(value=guidelines_html(profile), visible=True)
    if data["status"] == "empty":
        return gr.update(value="<p>Enter a draft to start.</p>", visible=True), hidden, guide
    affected = [row for row in data["sentences_list"] if row["initial_status"] != "passed" or row["corrected_sentence"]]
    if data["status"] in {"invalid", "unavailable", "failed"} or any(
        row["corrected_sentence"] is None for row in affected
    ):
        style, title = "review", "Review Required"
        note = ("Keep your original draft. No validated suggestion is available."
                if not any(row["corrected_sentence"] for row in affected)
                else "Some wording still needs your review. Keep the original where no validated suggestion is shown.")
    elif affected:
        style, title = "change", "Changes Recommended"
        note = "Review the suggested wording and check the facts before you use it."
    else:
        style, title = "pass", "Draft Passed"
        note = "No changes are suggested. Your original draft is unchanged."
    banner = f'<div class="product-result result-{style}" role="status"><h2>{title}</h2><p>{note}</p></div>'
    cards = "".join(_sentence_report(row, profile) for row in affected)
    return gr.update(value=banner, visible=True), gr.update(value=cards, visible=bool(cards)), guide


def local_analyze_compliance(user_text, selected_brand):
    try:
        result = run_isolated_compliance_audit(user_text, selected_brand)
        return (*render_audit(result, selected_brand), result)
    except Exception:
        return (
            gr.update(value='<div class="product-result result-review"><h2>Review Required</h2>'
                            '<p>The audit could not complete. Keep your original draft.</p></div>', visible=True),
            gr.update(value="", visible=False),
            gr.update(value=guidelines_html(), visible=True),
            None,
        )


def _technical(result):
    if not result:
        return ""
    metrics = result["metrics"]
    calls = metrics["llm"]
    body = [
        f"<p>LLM calls {calls['attempted']} · retries {calls['retries']} · audit time {metrics['elapsed_seconds']:.2f} s</p>"
    ]
    for sentence in result["sentences_list"]:
        body.append(f"<h4>Sentence {sentence['index'] + 1}</h4><ul>")
        for check in sentence["checks"] + sentence["final_candidate_checks"]:
            parts = [f"{check['filter_name']}: {check['status']}"]
            parts.extend(f"{k.replace('_', ' ')} {v:.3f}" for k, v in check["details"].items()
                         if k in {"similarity", "unconstructive_score", "threshold", "voice_score"})
            if check["reason"]:
                parts.append(check["reason"])
            body.append(f"<li>{escape(' · '.join(parts))}</li>")
        methods = [attempt["generation"].get("method", "LLM") for attempt in sentence["attempts"]]
        if methods:
            body.append(f"<li>Attempt methods: {escape(', '.join(methods))}</li>")
        body.append("</ul>")
    return '<div class="audit-technical">' + "".join(body) + "</div>"


def audit_for_ui(user_text, selected_brand):
    summary, report, guide, result = local_analyze_compliance(user_text, selected_brand)
    suggestions = [row["corrected_sentence"] for row in (result or {}).get("sentences_list", [])
                   if row["corrected_sentence"]]
    return (summary, report, guide, gr.update(value="\n".join(suggestions), visible=bool(suggestions)),
            _technical(result), json.dumps(result, ensure_ascii=False, indent=2) if result else "")


def pending():
    return ("<p>Checking your draft…</p>", gr.update(value="", visible=False),
            gr.update(value="", visible=False), "", "")


theme = gr.themes.Default(primary_hue="teal", neutral_hue="slate",
                          font=["system-ui", "-apple-system", "sans-serif"]).set(
    body_background_fill="#f3f8f6", body_background_fill_dark="#f3f8f6",
    body_text_color="#142d30", body_text_color_dark="#142d30",
    body_text_color_subdued="#405b5e", body_text_color_subdued_dark="#405b5e",
    block_background_fill_dark="#ffffff", background_fill_primary_dark="#ffffff",
    background_fill_secondary_dark="#f3f8f6", input_background_fill_dark="#f3f8f6",
    block_label_text_color="#375457", block_label_text_color_dark="#375457",
    block_title_text_color="#375457", block_title_text_color_dark="#375457",
    border_color_primary_dark="#d5e3df",
)
with gr.Blocks(title="Brand Guidance Tool", theme=theme, css=CSS, analytics_enabled=False) as demo:
    gr.HTML('<header id="product-intro"><h1>Brand Guidance Tool</h1>'
            '<p>Help NGO volunteers write in their organization’s voice.</p></header>')
    with gr.Column(elem_id="brand-form"):
        with gr.Row():
            brand_dropdown = gr.Dropdown(choices=[("Harbor Access Network (fictional NGO)", NGO_PROFILE_ID)],
                                         value=NGO_PROFILE_ID, label="Organization profile")
            preset = gr.Dropdown(choices=list(PRESETS), value=None, label="Try an example", elem_id="demo-preset")
        user_input = gr.Textbox(label="Your draft", placeholder="Paste a volunteer message or event update.",
                                lines=4, max_length=MAX_TEXT_LENGTH, elem_id="draft-text")
        submit_btn = gr.Button("Check Brand Alignment", variant="primary", elem_id="run-audit")
    status_banner = gr.HTML(value="", elem_id="audit-summary")
    report_display = gr.HTML(visible=False, elem_id="audit-report")
    suggestions = gr.Textbox(label="Copy suggested wording", interactive=False, show_copy_button=True,
                             visible=False, elem_id="copy-suggestion")
    with gr.Accordion("Organization guidelines", open=False):
        guide = gr.HTML(value=guidelines_html())
    with gr.Accordion("Technical Audit Details", open=False):
        technical = gr.HTML()
        with gr.Accordion("Structured execution trace", open=False):
            trace = gr.Textbox(label="Live audit JSON", lines=3, interactive=False, elem_id="audit-trace")
    preset.change(lambda selected: PRESETS.get(selected, ""), preset, user_input, queue=False, api_name=False)
    submit_btn.click(pending, outputs=[status_banner, report_display, suggestions, technical, trace],
                     queue=False, api_name=False).then(
        audit_for_ui, inputs=[user_input, brand_dropdown],
        outputs=[status_banner, report_display, guide, suggestions, technical, trace], api_name="audit",
    )


if __name__ == "__main__":
    demo.launch(server_name="127.0.0.1", share=False, show_error=False)
