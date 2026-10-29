"""Query Lambda behind API Gateway (HTTP API, payload format 2.0).

POST /query {"question": "...", "top_k": 4} -> answer, citations, token usage and estimated cost.
Set ``"include_context": true`` to also receive the retrieved passage text (used by the eval
harness to score faithfulness against a deployed stack).
"""

from __future__ import annotations

import base64
import json
import logging
import os
from typing import Any

from ..api_schema import MAX_QUESTION_CHARS, MAX_TOP_K, QueryRequest, validate_query
from ..config import PipelineConfig
from ..embeddings import BedrockEmbedder
from ..generation import BedrockGenerator
from ..observability import emit_metrics
from ..pipeline import RagPipeline
from ..pricing import Pricing
from ..vectorstores import from_env

logger = logging.getLogger()
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

__all__ = ["MAX_QUESTION_CHARS", "MAX_TOP_K", "handler", "parse_request"]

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


def parse_request(event: dict[str, Any]) -> QueryRequest:
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as error:
        raise ValueError("Request body must be JSON") from error
    return validate_query(payload)


def handler(
    event: dict[str, Any], context: Any = None, pipeline: RagPipeline | None = None
) -> dict[str, Any]:
    try:
        request = parse_request(event)
    except ValueError as error:
        return _response(400, {"error": str(error)})

    pipeline = pipeline or _get_pipeline()
    try:
        answer = pipeline.answer(request.question, request.top_k)
    except Exception:  # never leak internals to callers
        logger.exception("query failed")
        return _response(500, {"error": "Internal error"})

    body = answer.to_dict(include_context=request.include_context)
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
