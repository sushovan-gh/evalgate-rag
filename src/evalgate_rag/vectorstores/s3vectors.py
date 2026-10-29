"""Amazon S3 Vectors backend (the default): serverless, pay-per-use, no idle cost."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from .base import Hit, Record

_PUT_BATCH = 500  # service limit per PutVectors call
_DELETE_BATCH = 500


class S3VectorsStore:
    def __init__(self, bucket_name: str, index_name: str, client: Any | None = None) -> None:
        self.bucket_name = bucket_name
        self.index_name = index_name
        if client is None:
            import boto3

            client = boto3.client("s3vectors")
        self._client = client

    def upsert(self, records: Sequence[Record]) -> None:
        for start in range(0, len(records), _PUT_BATCH):
            batch = records[start : start + _PUT_BATCH]
            self._client.put_vectors(
                vectorBucketName=self.bucket_name,
                indexName=self.index_name,
                vectors=[
                    {"key": r.key, "data": {"float32": list(r.vector)}, "metadata": r.metadata} for r in batch
                ],
            )

    def query(self, vector: Sequence[float], top_k: int) -> list[Hit]:
        response = self._client.query_vectors(
            vectorBucketName=self.bucket_name,
            indexName=self.index_name,
            queryVector={"float32": list(vector)},
            topK=top_k,
            returnMetadata=True,
            returnDistance=True,
        )
        # The index is created with the cosine distance metric, so similarity = 1 - distance.
        return [
            Hit(v["key"], 1.0 - float(v.get("distance", 1.0)), dict(v.get("metadata") or {}))
            for v in response.get("vectors", [])
        ]

    def delete(self, keys: Sequence[str]) -> None:
        keys = list(keys)
        for start in range(0, len(keys), _DELETE_BATCH):
            self._client.delete_vectors(
                vectorBucketName=self.bucket_name,
                indexName=self.index_name,
                keys=keys[start : start + _DELETE_BATCH],
            )
