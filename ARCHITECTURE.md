# Architecture

Gradio and FastAPI share one local audit engine. The selected profile supplies synthetic BGE reference vectors, tone guidance and organization-authored rules. spaCy segments the draft and finds exact wording. BGE compares each sentence against reference examples. DeBERTa and a direct-insult rule check tone.

```mermaid
flowchart TD
    A[Select organization and enter draft] --> B[Segment into sentences]
    B --> C[Terminology, topic and tone checks]
    C -->|all pass| D[Leave draft unchanged]
    C -->|protected or uncertain wording| E[Human review]
    C -->|eligible authored replacement| F[Apply narrow terminology mapping]
    C -->|other suitable issues| G[Bounded local LLM attempts]
    F --> H[Recheck configured criteria and claims]
    G --> H
    H -->|pass| I[Separate suggestion for human review]
    H -->|unresolved| E
```

The exact replacement path requires both a configured NGO context cue and compatible usage in the sentence. Quotations, self-descriptions and legal or medical contexts are withheld. A deterministic candidate is rechecked before display. Suitable remaining issues can enter the existing bounded local Llama correction loop. Claim-preservation checks are conservative and cover selected linguistic signals, so the tool keeps unresolved candidates separate and each proposed change needs human judgment.

The showcase replays seven live audits of fictional NGO drafts. The Cedar Tool Library evaluation is a separate synthetic study using an earlier frozen configuration. An earlier AMD64 container ran inference under emulation with native Ollama on Docker Desktop. The current Dockerfile remains unbuilt.
