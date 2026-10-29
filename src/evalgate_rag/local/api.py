"""Local HTTP API with the same contract as the deployed ``POST /query`` endpoint.

    uvicorn evalgate_rag.local.api:app --port 8080      # or: evalgate-local serve

Environment: ``EVALGATE_CONFIG``, ``EVALGATE_PRICING``, ``EVALGATE_CORPUS`` (ingested at
startup unless ``EVALGATE_AUTO_INGEST=0``) plus the provider overrides in ``config/pipeline.yaml``.
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

try:
    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse
except ImportError as error:  # pragma: no cover - depends on the optional extra
    raise ImportError("The local API needs: pip install 'evalgate-rag[local]'") from error

from ..api_schema import validate_query
from .service import DEFAULT_CORPUS, LocalRag, load_settings

logger = logging.getLogger("evalgate_rag.local")


def _load_corpus(directory: Path) -> dict[str, str]:
    from evalgate.dataset import load_corpus

    return load_corpus(directory)


def create_app(rag: LocalRag | None = None, corpus_dir: str | Path | None = None) -> FastAPI:
    corpus_path = Path(corpus_dir or os.environ.get("EVALGATE_CORPUS", DEFAULT_CORPUS))
    state: dict[str, Any] = {"rag": rag}

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if state["rag"] is None:
            config, pricing = load_settings()
            state["rag"] = LocalRag(config, pricing)
        if os.environ.get("EVALGATE_AUTO_INGEST", "1") != "0" and corpus_path.is_dir():
            report = state["rag"].sync(_load_corpus(corpus_path))
            logger.info("corpus synced: %s", report.to_dict())
        yield

    app = FastAPI(
        title="evalgate-rag (local)",
        version="0.2.0",
        summary="Local equivalent of the deployed POST /query endpoint.",
        lifespan=lifespan,
    )

    def get_rag() -> LocalRag:
        return state["rag"]

    @app.get("/healthz")
    def healthz() -> dict[str, Any]:
        return {"status": "ok", **get_rag().describe()}

    @app.post("/query")
    async def query(request: Request) -> JSONResponse:
        try:
            payload = json.loads(await request.body() or b"{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            return JSONResponse({"error": "Request body must be JSON"}, status_code=400)
        try:
            parsed = validate_query(payload)
        except ValueError as error:
            return JSONResponse({"error": str(error)}, status_code=400)
        rag = get_rag()
        try:
            answer = rag.answer(parsed.question, parsed.top_k)
        except Exception:  # same policy as the Lambda: never leak internals to callers
            logger.exception("query failed")
            return JSONResponse({"error": "Internal error"}, status_code=500)
        body = answer.to_dict(include_context=parsed.include_context)
        body["config_fingerprint"] = rag.config.fingerprint()
        return JSONResponse(body)

    @app.post("/ingest")
    def ingest() -> dict[str, Any]:
        """Re-sync the configured corpus directory (only changed documents are re-embedded)."""
        return get_rag().sync(_load_corpus(corpus_path)).to_dict()

    return app


app = create_app()
