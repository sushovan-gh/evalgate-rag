"""Query Lambda behind API Gateway (HTTP API, payload format 2.0).

POST /query {"question": "...", "top_k": 4} -> answer, citations, token usage and estimated cost.
"""

from __future__ import annotations

import base64
import json
import logging
import os
from typing import Any

from ..config import PipelineConfig
from ..embeddings import BedrockEmbedder
from ..generation import BedrockGenerator
from ..observability import emit_metrics
from ..pipeline import RagPipeline
from ..pricing import Pricing
from ..vectorstores import from_env

logger = logging.getLogger()
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

MAX_QUESTION_CHARS = 2000
MAX_TOP_K = 20

_pipeline: RagPipeline | None = None


def _get_pipeline() -> RagPipeline:
    global _pipeline
    if _pipeline is None:
        config = PipelineConfig.from_env()
        _pipeline = RagPipeline(
            config=config,
            embedder=BedrockEmbedder(config.embedding.model_id, config.embedding.dimensions),
            store=from_env(),
            generator=BedrockGenerator(config.generation.model_id),
            pricing=Pricing.from_env(),
        )
    return _pipeline


def _response(status: int, body: dict[str, Any]) -> dict[str, Any]:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }


def parse_request(event: dict[str, Any]) -> tuple[str, int | None]:
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as error:
        raise ValueError("Request body must be JSON") from error
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object")
    question = payload.get("question")
    if not isinstance(question, str) or not question.strip():
        raise ValueError("'question' must be a non-empty string")
    if len(question) > MAX_QUESTION_CHARS:
        raise ValueError(f"'question' must be at most {MAX_QUESTION_CHARS} characters")
    top_k = payload.get("top_k")
    if top_k is not None and (not isinstance(top_k, int) or not 1 <= top_k <= MAX_TOP_K):
        raise ValueError(f"'top_k' must be an integer between 1 and {MAX_TOP_K}")
    return question.strip(), top_k


def handler(
    event: dict[str, Any], context: Any = None, pipeline: RagPipeline | None = None
) -> dict[str, Any]:
    try:
        question, top_k = parse_request(event)
    except ValueError as error:
        return _response(400, {"error": str(error)})

    pipeline = pipeline or _get_pipeline()
    try:
        answer = pipeline.answer(question, top_k)
    except Exception:  # never leak internals to callers
        logger.exception("query failed")
        return _response(500, {"error": "Internal error"})

    body = answer.to_dict()
    body["config_fingerprint"] = pipeline.config.fingerprint()
    emit_metrics(
        {
            "Latency": (answer.latency_ms, "Milliseconds"),
            "InputTokens": (answer.usage.input_tokens, "Count"),
            "OutputTokens": (answer.usage.output_tokens, "Count"),
            "RetrievedChunks": (len(answer.citations), "Count"),
            "EstimatedCostUSD": (answer.cost.get("total_usd", 0.0), "None"),
        },
        {"Service": "query", "Environment": os.environ.get("ENVIRONMENT", "dev")},
        properties={"config_fingerprint": body["config_fingerprint"]},
    )
    return _response(200, body)
