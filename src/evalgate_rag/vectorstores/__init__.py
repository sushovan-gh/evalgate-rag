"""Swappable vector-store backends.

AWS: ``s3vectors`` (default) and ``opensearch``. Local: ``faiss`` (optionally persisted to
disk) and ``memory``. Every backend implements the same three operations (``upsert``, ``query``,
``delete``). The AWS Terraform vector-store modules mirror this: each one exports the same output contract
(``backend``, ``lambda_environment``, ``read_policy_json``, ``write_policy_json``), so switching
backends is a one-line change in an environment root and requires no change to the Lambda code.
"""

from __future__ import annotations

import os
from collections.abc import Mapping

from .base import Hit, Record, VectorStore
from .memory import InMemoryVectorStore

__all__ = ["Hit", "InMemoryVectorStore", "Record", "VectorStore", "from_env"]


def from_env(environ: Mapping[str, str] | None = None) -> VectorStore:
    """Build the backend selected by ``VECTOR_STORE_BACKEND`` (set by Terraform)."""
    environ = os.environ if environ is None else environ
    backend = environ.get("VECTOR_STORE_BACKEND", "s3vectors")
    if backend == "s3vectors":
        from .s3vectors import S3VectorsStore

        return S3VectorsStore(
            bucket_name=environ["S3VECTORS_BUCKET_NAME"],
            index_name=environ["S3VECTORS_INDEX_NAME"],
        )
    if backend == "opensearch":
        from .opensearch import OpenSearchServerlessStore

        return OpenSearchServerlessStore(
            endpoint=environ["OPENSEARCH_ENDPOINT"],
            index_name=environ["OPENSEARCH_INDEX_NAME"],
            region=environ.get("AWS_REGION", "us-east-1"),
        )
    if backend == "memory":
        return InMemoryVectorStore()
    if backend == "faiss":
        from .faiss_store import FaissVectorStore

        return FaissVectorStore.open(
            environ.get("EVALGATE_INDEX_DIR", ".local/index"),
            dimension=int(environ["EMBEDDING_DIMENSIONS"]),
            metric=environ.get("DISTANCE_METRIC", "cosine"),
        )
    raise ValueError(f"Unknown VECTOR_STORE_BACKEND: {backend!r}")
