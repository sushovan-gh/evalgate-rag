"""Ingestion Lambda: S3 ObjectCreated/ObjectRemoved -> chunk -> embed -> vector store.

A small JSON manifest per source document records the vector keys written, so re-uploading a
shorter document removes stale chunks and deleting a document removes all of its vectors.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any
from urllib.parse import unquote_plus

from ..config import PipelineConfig
from ..embeddings import BedrockEmbedder
from ..generation import ExtractiveGenerator
from ..observability import emit_metrics
from ..pipeline import RagPipeline
from ..vectorstores import from_env

logger = logging.getLogger()
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

SUPPORTED_SUFFIXES = (".md", ".markdown", ".txt")
MAX_OBJECT_BYTES = 5 * 1024 * 1024

_s3: Any = None
_pipeline: RagPipeline | None = None


def _clients() -> tuple[Any, RagPipeline]:
    global _s3, _pipeline
    if _pipeline is None:
        import boto3

        config = PipelineConfig.from_env()
        _s3 = boto3.client("s3")
        _pipeline = RagPipeline(
            config=config,
            embedder=BedrockEmbedder(config.embedding.model_id, config.embedding.dimensions),
            store=from_env(),
            generator=ExtractiveGenerator(),  # unused during ingestion
        )
    return _s3, _pipeline


def _manifest_key(source_key: str) -> str:
    prefix = os.environ.get("MANIFEST_PREFIX", "manifests/")
    return f"{prefix}{source_key}.json"


def _read_manifest(s3: Any, bucket: str, source_key: str) -> list[str]:
    try:
        obj = s3.get_object(Bucket=bucket, Key=_manifest_key(source_key))
    except s3.exceptions.NoSuchKey:
        return []
    return list(json.loads(obj["Body"].read()).get("keys", []))


def _write_manifest(s3: Any, bucket: str, source_key: str, keys: list[str]) -> None:
    s3.put_object(
        Bucket=bucket,
        Key=_manifest_key(source_key),
        Body=json.dumps({"source": source_key, "keys": keys}).encode(),
        ContentType="application/json",
    )


def process_record(record: dict[str, Any], s3: Any, pipeline: RagPipeline) -> dict[str, Any]:
    bucket = record["s3"]["bucket"]["name"]
    key = unquote_plus(record["s3"]["object"]["key"])
    event_name = record.get("eventName", "")
    previous = _read_manifest(s3, bucket, key)

    if event_name.startswith("ObjectRemoved"):
        pipeline.store.delete(previous)
        s3.delete_object(Bucket=bucket, Key=_manifest_key(key))
        return {"key": key, "action": "deleted", "vectors": len(previous)}

    if not key.lower().endswith(SUPPORTED_SUFFIXES):
        return {"key": key, "action": "skipped", "reason": "unsupported file type"}
    if int(record["s3"]["object"].get("size", 0)) > MAX_OBJECT_BYTES:
        return {"key": key, "action": "skipped", "reason": "object too large"}

    body = s3.get_object(Bucket=bucket, Key=key)["Body"].read().decode("utf-8", errors="replace")
    written = pipeline.ingest(key, body)
    stale = sorted(set(previous) - set(written))
    if stale:
        pipeline.store.delete(stale)
    _write_manifest(s3, bucket, key, written)
    return {"key": key, "action": "indexed", "vectors": len(written), "stale_removed": len(stale)}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    s3, pipeline = _clients()
    results = [process_record(r, s3, pipeline) for r in event.get("Records", [])]
    indexed = sum(r.get("vectors", 0) for r in results if r["action"] == "indexed")
    emit_metrics(
        {"DocumentsProcessed": (len(results), "Count"), "ChunksIndexed": (indexed, "Count")},
        {"Service": "ingest", "Environment": os.environ.get("ENVIRONMENT", "dev")},
    )
    logger.info(json.dumps({"results": results}))
    return {"results": results}
