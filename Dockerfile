FROM python:3.12.13-slim-bookworm

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 \
    GRADIO_ANALYTICS_ENABLED=False OLLAMA_HOST=http://127.0.0.1:11434 \
    HF_HOME=/tmp/huggingface HF_HUB_CACHE=/models/hub XDG_CACHE_HOME=/tmp/.cache

WORKDIR /app
COPY deploy/requirements-linux-candidate.txt /tmp/requirements-linux-candidate.txt
RUN test "$(uname -m)" = x86_64 \
    && python -m pip install --no-cache-dir --only-binary=:all: --no-deps \
       --index-url https://download.pytorch.org/whl/cpu 'torch==2.6.0+cpu' \
    && python -m pip install --no-cache-dir --only-binary=:all: --no-deps \
       -r /tmp/requirements-linux-candidate.txt \
    && python -m pip check \
    && groupadd --gid 10001 app \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin app

COPY --chown=10001:10001 Code/api.py Code/local_engine.py Code/LLMScript.py Code/ui_app.py /app/
COPY --chown=10001:10001 Code/src/__init__.py Code/src/config.py Code/src/ngo_profile.py Code/src/ngo-profile.json /app/src/
COPY --chown=10001:10001 Code/src/aggregation/__init__.py Code/src/aggregation/aggregator.py /app/src/aggregation/
COPY --chown=10001:10001 Code/src/ingestion/__init__.py Code/src/ingestion/sentence_segmenter.py /app/src/ingestion/
COPY --chown=10001:10001 Code/src/filters/claim_guard.py Code/src/filters/context_filter.py Code/src/filters/rule_filter.py Code/src/filters/tone_filter.py /app/src/filters/
COPY --chown=10001:10001 Code/src/filters/cedar-tool-library_metadata.json Code/src/filters/cedar-tool-library_vectors.npy Code/src/filters/harbor-access-network_metadata.json Code/src/filters/harbor-access-network_vectors.npy /app/src/filters/
COPY --chown=10001:10001 Code/output/synthetic_rules.json /app/output/

USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=20s --start-period=55s \
    CMD ["python", "-c", "import urllib.request as u; u.build_opener(u.ProxyHandler({})).open('http://127.0.0.1:8000/health', timeout=4).close()"]
CMD ["python", "-m", "api"]
