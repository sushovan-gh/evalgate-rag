"""Amazon OpenSearch Serverless (vector search collection) backend.

Requests are signed with SigV4 using botocore, which ships with the Lambda Python runtime,
so the function package has no third-party dependencies.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from typing import Any

from .base import Hit, Record

Transport = Callable[[str, str, bytes | None], tuple[int, dict[str, Any]]]


def _signed_transport(region: str) -> Transport:
    import boto3
    from botocore.auth import SigV4Auth
    from botocore.awsrequest import AWSRequest

    credentials = boto3.Session().get_credentials()

    def send(method: str, url: str, body: bytes | None) -> tuple[int, dict[str, Any]]:
        headers = {"Content-Type": "application/json"}
        request = AWSRequest(method=method, url=url, data=body, headers=headers)
        SigV4Auth(credentials, "aoss", region).add_auth(request)
        http_request = urllib.request.Request(  # noqa: S310 - https endpoint from configuration
            url, data=body, method=method, headers=dict(request.headers.items())
        )
        try:
            with urllib.request.urlopen(http_request, timeout=10) as response:  # noqa: S310
                return response.status, json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read() or b"{}")

    return send


class OpenSearchServerlessStore:
    def __init__(
        self,
        endpoint: str,
        index_name: str,
        region: str,
        dimensions: int | None = None,
        transport: Transport | None = None,
    ) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.index_name = index_name
        self.dimensions = dimensions
        self._send = transport or _signed_transport(region)
        self._index_ready = False

    def _url(self, path: str) -> str:
        return f"{self.endpoint}/{self.index_name}{path}"

    def ensure_index(self, dimensions: int) -> None:
        if self._index_ready:
            return
        status, _ = self._send("HEAD", self._url(""), None)
        if status == 404:
            mapping = {
                "settings": {"index": {"knn": True}},
                "mappings": {
                    "properties": {
                        "embedding": {
                            "type": "knn_vector",
                            "dimension": dimensions,
                            "method": {"name": "hnsw", "engine": "faiss", "space_type": "innerproduct"},
                        },
                        "text": {"type": "text"},
                        "source": {"type": "keyword"},
                    }
                },
            }
            status, body = self._send("PUT", self._url(""), json.dumps(mapping).encode())
            if status >= 300:
                raise RuntimeError(f"Failed to create index: {status} {body}")
        self._index_ready = True

    def upsert(self, records: Sequence[Record]) -> None:
        if not records:
            return
        self.ensure_index(self.dimensions or len(records[0].vector))
        lines: list[str] = []
        for record in records:
            lines.append(json.dumps({"index": {"_index": self.index_name, "_id": record.key}}))
            lines.append(json.dumps({"embedding": list(record.vector), **record.metadata}))
        status, body = self._send("POST", f"{self.endpoint}/_bulk", ("\n".join(lines) + "\n").encode())
        if status >= 300 or body.get("errors"):
            raise RuntimeError(f"Bulk upsert failed: {status}")

    def query(self, vector: Sequence[float], top_k: int) -> list[Hit]:
        query = {
            "size": top_k,
            "query": {"knn": {"embedding": {"vector": list(vector), "k": top_k}}},
            "_source": {"excludes": ["embedding"]},
        }
        status, body = self._send("POST", self._url("/_search"), json.dumps(query).encode())
        if status >= 300:
            raise RuntimeError(f"Search failed: {status}")
        return [
            Hit(h["_id"], float(h["_score"]), dict(h.get("_source") or {}))
            for h in body.get("hits", {}).get("hits", [])
        ]

    def delete(self, keys: Sequence[str]) -> None:
        if not keys:
            return
        lines = [json.dumps({"delete": {"_index": self.index_name, "_id": k}}) for k in keys]
        self._send("POST", f"{self.endpoint}/_bulk", ("\n".join(lines) + "\n").encode())
