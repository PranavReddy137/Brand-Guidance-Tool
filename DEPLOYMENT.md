# Fresh-clone setup and deployment

These instructions target macOS Apple Silicon with Python 3.12.13. The startup commands were verified from a checkout containing only the public files, using an existing Python environment and model caches. Installing from scratch still needs verification. Initial setup downloads software and model weights. Review their terms before downloading. Use directories you control for the environment and caches.

```sh
cd Brand-Guidance-Tool
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes --only-binary=:all: -r deploy/requirements-macos-arm64.lock
python -m pip check
export HF_HUB_CACHE="$PWD/models/huggingface/hub"
export OLLAMA_MODELS="$PWD/models/ollama"
mkdir -p "$HF_HUB_CACHE" "$OLLAMA_MODELS"
```

Install Ollama from its [official source](https://ollama.com/download). The verified local setup used version 0.40.20. Install using official instructions and confirm `ollama --version`. Download the frozen Hugging Face revisions using the installed `huggingface_hub`. `snapshot_download` populates the cache. Setting `main` points the offline loader to the pinned revision. Use a dedicated cache so this does not replace another application's reference.

```sh
python - <<'PY'
from huggingface_hub import snapshot_download
from pathlib import Path
import os
cache = Path(os.environ['HF_HUB_CACHE'])
for repo, rev in [('BAAI/bge-small-en-v1.5','5c38ec7c405ec4b44b94cc5a9bb96e735b38267a'), ('cross-encoder/nli-deberta-v3-small','fa2804872c3b4bd748f38c0185cc85775361e735')]:
    snapshot_download(repo_id=repo, revision=rev, cache_dir=str(cache))
    refs = cache / ('models--' + repo.replace('/', '--')) / 'refs'
    refs.mkdir(parents=True, exist_ok=True)
    (refs / 'main').write_text(rev)
PY
# In a separate terminal with the same OLLAMA_MODELS:
OLLAMA_HOST=127.0.0.1:11434 ollama serve
# In the setup terminal:
OLLAMA_HOST=127.0.0.1:11434 ollama pull llama3.2:3b-instruct-q4_K_M
```

Official model pages: [BGE](https://huggingface.co/BAAI/bge-small-en-v1.5), [DeBERTa NLI](https://huggingface.co/cross-encoder/nli-deberta-v3-small), [Llama 3.2 on Ollama](https://ollama.com/library/llama3.2). The spaCy `en_core_web_sm` 3.8.0 wheel comes from the official explosion model release in the lock. The frozen Cedar benchmark used Llama weight digest `sha256:dde5aa3fc5ffc17176b5e8bdc82f587b24b2678c6c66101bf7da77af9f7ccdff`; compare the local manifest, since tags can move. License/availability and dependency resolution may change. Other platforms need their own environment resolution.

For subsequent offline operation in each terminal, activate the environment and set the same `HF_HUB_CACHE` and `OLLAMA_MODELS`, then:

```sh
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
export GRADIO_ANALYTICS_ENABLED=False OLLAMA_HOST=http://127.0.0.1:11434 OLLAMA_NO_CLOUD=1
# Start ollama serve separately if not already running, then from the repository root:
cd Code
python -B ui_app.py       # http://127.0.0.1:7860
# Or, in another shell in Code with the same environment:
python -B api.py          # http://127.0.0.1:8000
```

Example: `curl --json '{"profile":"harbor-access-network","text":"Our volunteers can help disabled people find the accessible entrance at the community centre."}' http://127.0.0.1:8000/audit`. `/ready` checks availability and can load models. HTTP 200 can still contain review or exhausted results, 503 indicates unavailability, and 429 indicates a busy worker. Read `/docs` for the schema. Stop each service with Ctrl+C. Keep the services loopback-only.

From `Code`, run `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 python -m pytest -q -p no:cacheprovider tests`. All 118 public unit and API tests passed locally with the existing environment and model doubles. A separate native check reached Gradio and FastAPI, verified model readiness, and exercised the NGO terminology audit. The repository includes a GitHub Actions workflow for unit and API tests. Hosted CI remains unverified.

An earlier `linux/amd64` image ran inference on ARM64 Docker Desktop through a relay to native Ollama. Its original baked probe had a 3-second timeout; `--health-timeout=20s --health-start-period=55s` was verified as a runtime override. The current Dockerfile includes those probe timings and remains unbuilt. A passing audit took 1.136 s natively and 44.063 s in emulated Docker. A correction audit took 5.415 s natively and 86.547 s in emulated Docker. These timings reflect individual runs. Prefer native execution on Apple Silicon for demonstrations. A historical AWS deployment is independently unverified.

The earlier tested image predates the current Dockerfile and Gradio interface. Its exact build configuration cannot be reproduced from this checkout.

The live app opens with the fictional NGO profile. Review the result and use the copy control only for wording that passed configured checks. The current Dockerfile allowlists the fictional profile and reference assets.
