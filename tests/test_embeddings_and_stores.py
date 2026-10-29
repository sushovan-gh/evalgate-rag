import json
import math

import pytest

from evalgate_rag.embeddings import BedrockEmbedder, HashingEmbedder
from evalgate_rag.vectorstores import InMemoryVectorStore, Record, from_env
from evalgate_rag.vectorstores.opensearch import OpenSearchServerlessStore
from evalgate_rag.vectorstores.s3vectors import S3VectorsStore


def test_hashing_embedder_is_deterministic_and_normalised():
    emb = HashingEmbedder(64)
    a = emb.embed_one("rotate encryption keys")
    assert a == emb.embed_one("rotate encryption keys")
    assert math.isclose(sum(v * v for v in a), 1.0, rel_tol=1e-9)
    assert len(a) == 64


def test_hashing_embedder_similarity_orders_related_text_first():
    emb = HashingEmbedder(256)
    store = InMemoryVectorStore()
    docs = {"keys": "Encryption keys are rotated every 90 days.", "billing": "The Pro plan costs 6 dollars."}
    store.upsert([Record(k, emb.embed_one(t), {"text": t}) for k, t in docs.items()])
    hits = store.query(emb.embed_one("How often are encryption keys rotated?"), 2)
    assert hits[0].key == "keys"
    assert hits[0].score > hits[1].score


def test_hashing_embedder_rejects_bad_dims():
    with pytest.raises(ValueError):
        HashingEmbedder(0)


def test_bedrock_embedder_uses_titan_payload(stub_bedrock):
    result = BedrockEmbedder("amazon.titan-embed-text-v2:0", 8, client=stub_bedrock).embed(["a", "b"])
    assert len(result.vectors) == 2 and len(result.vectors[0]) == 8
    assert result.input_tokens == 10
    body = json.loads(stub_bedrock.invocations[0]["body"])
    assert body == {"inputText": "a", "dimensions": 8, "normalize": True}


def test_memory_store_delete_and_len():
    store = InMemoryVectorStore()
    store.upsert([Record("a", [1, 0]), Record("b", [0, 1])])
    store.delete(["a", "missing"])
    assert len(store) == 1
    assert store.query([0, 1], 5)[0].key == "b"


class FakeS3Vectors:
    def __init__(self):
        self.put_calls = []
        self.deleted = []

    def put_vectors(self, **kw):
        self.put_calls.append(kw)

    def query_vectors(self, **kw):
        assert kw["returnMetadata"] and kw["returnDistance"]
        return {"vectors": [{"key": "k1", "distance": 0.25, "metadata": {"source": "a.md"}}]}

    def delete_vectors(self, **kw):
        self.deleted.append(kw["keys"])


def test_s3vectors_store_batches_and_converts_distance():
    fake = FakeS3Vectors()
    store = S3VectorsStore("bucket", "index", client=fake)
    store.upsert([Record(f"k{i}", [0.1, 0.2]) for i in range(1001)])
    assert [len(c["vectors"]) for c in fake.put_calls] == [500, 500, 1]
    assert fake.put_calls[0]["vectors"][0]["data"] == {"float32": [0.1, 0.2]}
    hits = store.query([0.1, 0.2], 3)
    assert hits[0].key == "k1" and hits[0].score == pytest.approx(0.75)
    store.delete([f"k{i}" for i in range(600)])
    assert [len(k) for k in fake.deleted] == [500, 100]


def test_opensearch_store_creates_index_and_queries():
    calls = []

    def transport(method, url, body):
        calls.append((method, url, json.loads(body.decode().splitlines()[0]) if body else None))
        if method == "HEAD":
            return 404, {}
        if url.endswith("/_search"):
            return 200, {"hits": {"hits": [{"_id": "k1", "_score": 0.9, "_source": {"text": "t"}}]}}
        return 200, {"errors": False}

    store = OpenSearchServerlessStore(
        "https://abc.aoss.amazonaws.com/", "rag", "us-east-1", transport=transport
    )
    store.upsert([Record("k1", [0.1, 0.2], {"text": "t"})])
    assert calls[1][0] == "PUT"
    assert calls[1][2]["mappings"]["properties"]["embedding"]["dimension"] == 2
    assert calls[2][1] == "https://abc.aoss.amazonaws.com/_bulk"
    hits = store.query([0.1, 0.2], 1)
    assert hits[0].key == "k1" and hits[0].metadata == {"text": "t"}


def test_from_env_selects_backend():
    assert isinstance(from_env({"VECTOR_STORE_BACKEND": "memory"}), InMemoryVectorStore)
    with pytest.raises(ValueError):
        from_env({"VECTOR_STORE_BACKEND": "nope"})
