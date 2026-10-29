# Local mode image: FastAPI query API (port 8080) and Streamlit demo (port 8501).
# No AWS account or credentials are needed. Build with real local embeddings via
#   docker build --build-arg EXTRAS=local,local-ml,demo .
FROM python:3.12-slim AS runtime

ARG EXTRAS=local,demo
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    EVALGATE_INDEX_DIR=/data/index \
    EVALGATE_HOST=0.0.0.0 \
    EVALGATE_PORT=8080

RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /app --shell /usr/sbin/nologin app \
    && mkdir -p /app /data/index \
    && chown -R app:app /data

WORKDIR /app

COPY pyproject.toml README.md LICENSE NOTICE ./
COPY src ./src
RUN pip install ".[${EXTRAS}]"

COPY config ./config
COPY eval ./eval
COPY demo ./demo

USER app
VOLUME ["/data"]
EXPOSE 8080 8501

HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --retries=5 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f\"http://127.0.0.1:{os.environ.get('EVALGATE_PORT', '8080')}/healthz\", timeout=2)"]

CMD ["evalgate-local", "serve"]
