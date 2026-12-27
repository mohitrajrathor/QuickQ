# syntax=docker/dockerfile:1.7
# QuickQ backend - production image (FastAPI API + Celery worker share this image).
#
#   docker build -t quickq-api ./backend
#   docker run -p 8000:8000 --env-file .env quickq-api
#
# Stages: deps (uv, CPU-only torch) -> models (bake HF + flashrank weights) -> runtime (non-root).

ARG PYTHON_IMAGE=python:3.13-slim-bookworm

# Demo knowledge base for scripts/seed_demo.py. Empty by default; CI/CD overrides it with
#   --build-context demo_kb=eval/datasets/quickq_kb   (build-contexts: in build-push-action)
FROM scratch AS demo_kb

# ---------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS deps

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv

RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential libpq-dev \
 && rm -rf /var/lib/apt/lists/*

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON=/usr/local/bin/python3.13

WORKDIR /build
COPY pyproject.toml uv.lock ./
# torch resolves from the pytorch CPU index via [tool.uv.sources] in pyproject.toml,
# so no CUDA wheels are pulled. --frozen: install exactly what uv.lock pins.
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project \
 && /opt/venv/bin/python -c "import torch; assert not torch.version.cuda, 'CUDA torch slipped in'; print('torch', torch.__version__)"

# ---------------------------------------------------------------------------
FROM deps AS models

ARG EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
ARG GUARDRAILS_MODEL=unitary/toxic-bert
ARG RERANK_MODELS="ms-marco-MiniLM-L-12-v2 ms-marco-TinyBERT-L-2-v2"

ENV HF_HOME=/opt/models/hf
RUN /opt/venv/bin/python - <<PY
from huggingface_hub import snapshot_download
from flashrank import Ranker

for repo in ("${EMBEDDING_MODEL}", "${GUARDRAILS_MODEL}"):
    # safetensors only: skips duplicate pytorch_model.bin / TF / flax / onnx weights (~600 MB)
    snapshot_download(repo, ignore_patterns=["*.bin", "*.h5", "*.msgpack", "*.ot", "onnx/*", "openvino/*", "*.tflite", "coreml/*"])
    print("cached", repo)

for name in "${RERANK_MODELS}".split():
    Ranker(model_name=name, cache_dir="/opt/models/flashrank")
    print("cached flashrank", name)
PY

# offline smoke-load: a missing/broken cache fails the build, not the first request
RUN HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 /opt/venv/bin/python - <<PY
from sentence_transformers import SentenceTransformer
from transformers import pipeline
print(SentenceTransformer("${EMBEDDING_MODEL}").encode(["warmup"]).shape)
print(pipeline("text-classification", model="${GUARDRAILS_MODEL}")("warmup"))
PY
# hub writes some cache files 0600; the runtime user (uid 10001) must be able to read them
RUN chmod -R a+rX /opt/models

# ---------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS runtime

LABEL org.opencontainers.image.title="quickq-backend" \
      org.opencontainers.image.source="https://github.com/mohitrajrathor/QuickQ"

RUN apt-get update \
 && apt-get install -y --no-install-recommends libpq5 tini \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --home-dir /app --shell /usr/sbin/nologin app

ARG GIT_SHA=dev
ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HF_HOME=/opt/models/hf \
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    HF_HUB_DISABLE_TELEMETRY=1 \
    TOKENIZERS_PARALLELISM=false \
    RERANK_CACHE_DIR=/opt/models/flashrank \
    OMP_NUM_THREADS=2 \
    PORT=8000 \
    WEB_CONCURRENCY=1 \
    APP_VERSION=${GIT_SHA}

COPY --from=deps /opt/venv /opt/venv
COPY --from=models /opt/models /opt/models

WORKDIR /app
COPY --chown=app:app . .
COPY --from=demo_kb --chown=app:app / /app/demo_kb/

USER app
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8000\")}/health', timeout=4)" || exit 1

# One async uvicorn process per container: torch already uses both vCPUs for
# inference (OMP_NUM_THREADS=2), models are loaded once (~1 GB RSS), and
# in-process Prometheus metrics stay consistent. Scale out via Cloud Run instances.
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --workers ${WEB_CONCURRENCY} --proxy-headers --forwarded-allow-ips '*' --timeout-keep-alive 75 --no-server-header"]
