# Brand Guidance Tool

Brand Guidance Tool helps NGO volunteers align drafts with organizational terminology, tone and messaging guidelines. In the local Gradio app, select a profile, paste a draft and choose **Check Brand Alignment**. Review the result, highlighted wording and any suggested correction. Keep the original draft and review facts, meaning and publication requirements before using a suggestion.

[Recruiter showcase](docs/index.html) · [Architecture](ARCHITECTURE.md) · [Local deployment](DEPLOYMENT.md) · [Technical evaluation](EVALUATION.md)

The project began as a freelance tool for NGO volunteer communications. It runs audits locally and revalidates corrections before presenting them for review.

The showcase presents seven recorded Gradio audits of fictional NGO drafts. The separate Cedar Tool Library benchmark uses a synthetic workload and an earlier frozen configuration.

Gradio and FastAPI use the same local engine. The API exposes `/health`, `/ready`, `/profiles` and `/audit`. The API still accepts the explicit Cedar profile for evaluation compatibility. See the deployment notes for the pinned environment and cached models. An earlier Docker image ran actual local inference. The current Dockerfile remains unbuilt.
