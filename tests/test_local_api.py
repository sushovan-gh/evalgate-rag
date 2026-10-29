import pytest

pytest.importorskip("faiss")
pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

from evalgate.runner import HttpApiTarget
from evalgate_rag.config import PipelineConfig
from evalgate_rag.local.api import create_app
from evalgate_rag.local.service import LocalRag

from .test_pipeline_and_pricing import PRICING


@pytest.fixture
def client(tmp_path, repo_root, monkeypatch):
    monkeypatch.delenv("EVALGATE_AUTO_INGEST", raising=False)
    config = PipelineConfig.from_mapping({"local": {"index_dir": str(tmp_path / "idx")}})
    rag = LocalRag(config, PRICING, environ={})
    with TestClient(create_app(rag, corpus_dir=repo_root / "eval" / "corpus")) as test_client:
        yield test_client


def test_health_reports_ingested_corpus(client):
    body = client.get("/healthz").json()
    assert body["status"] == "ok" and body["documents"] == 8 and body["chunks"] > 0
    assert body["vector_store"] == "faiss"


def test_query_contract_matches_lambda(client):
    response = client.post("/query", json={"question": "How do I export a notebook?", "top_k": 2})
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"answer", "citations", "usage", "cost_usd", "latency_ms", "config_fingerprint"}
    assert len(body["citations"]) == 2 and body["citations"][0]["source"] == "export-and-backup.md"
    assert body["cost_usd"]["total_usd"] > 0
    with_context = client.post("/query", json={"question": "export", "include_context": True}).json()
    assert len(with_context["contexts"]) == len(with_context["citations"])


@pytest.mark.parametrize(
    "payload",
    [
        b"not json",
        b"[1]",
        b'{"question": ""}',
        b'{"question": "q", "top_k": 99}',
        b'{"question": "q", "top_k": true}',
    ],
)
def test_query_validation(client, payload):
    response = client.post("/query", content=payload, headers={"Content-Type": "application/json"})
    assert response.status_code == 400 and "error" in response.json()


def test_internal_errors_are_not_leaked(client, monkeypatch):
    def boom(self, question, top_k=None):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(LocalRag, "answer", boom)
    response = client.post("/query", json={"question": "q"})
    assert response.status_code == 500 and "secret" not in response.text


def test_ingest_endpoint_is_incremental(client):
    body = client.post("/ingest").json()
    assert body["unchanged"] == 8 and body["added"] == []


def test_http_api_target_requires_https_only_when_signing():
    with pytest.raises(ValueError, match="https"):
        HttpApiTarget("http://127.0.0.1:8080", "us-east-1", sign=True)
    with pytest.raises(ValueError):
        HttpApiTarget("ftp://example.com", "us-east-1", sign=False)
    target = HttpApiTarget("http://127.0.0.1:8080/", "us-east-1", sign=False)
    assert target.url == "http://127.0.0.1:8080/query"
