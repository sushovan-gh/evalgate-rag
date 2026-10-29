import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from evalgate_rag.config import LocalConfig, PipelineConfig
from evalgate_rag.embeddings import HashingEmbedder
from evalgate_rag.generation import ExtractiveGenerator
from evalgate_rag.local.providers import (
    OpenAICompatibleGenerator,
    SentenceTransformerEmbedder,
    build_embedder,
    build_generator,
)

pytest.importorskip("faiss")

from evalgate_rag.local.service import LocalRag, load_settings

CORPUS = {
    "keys.md": "# Keys\n\nEncryption keys are rotated every 90 days.",
    "export.md": "# Export\n\nNotebooks can be exported as a ZIP archive of Markdown files.",
}


# -- configuration ---------------------------------------------------------------------------
def test_local_section_is_parsed_and_excluded_from_fingerprint(repo_root):
    config = PipelineConfig.load(repo_root / "config" / "pipeline.yaml")
    assert config.local.vector_store == "faiss"
    assert config.local.embedding_provider == "hashing"
    other = PipelineConfig.from_mapping(
        {**config.to_dict(), "local": {"embedding_provider": "sentence-transformers"}}
    )
    assert other.fingerprint() == config.fingerprint()
    assert PipelineConfig.from_mapping(
        {k: v for k, v in config.to_dict().items() if k != "local"}
    ).fingerprint() == (config.fingerprint())


def test_env_overrides_and_validation():
    local = LocalConfig().with_env(
        {
            "EVALGATE_GENERATION_PROVIDER": "ollama",
            "EVALGATE_LLM_MODEL": "qwen2.5:3b",
            "EVALGATE_INDEX_DIR": "/tmp/idx",
            "EVALGATE_EMBEDDING_PROVIDER": "",
        }
    )
    assert (local.generation_provider, local.generation_model, local.index_dir) == (
        "ollama",
        "qwen2.5:3b",
        "/tmp/idx",
    )
    assert local.embedding_provider == "hashing"
    with pytest.raises(ValueError):
        LocalConfig(generation_provider="magic")
    with pytest.raises(ValueError):
        LocalConfig().with_env({"EVALGATE_VECTOR_STORE": "s3vectors"})


def test_load_settings_with_profiles(repo_root):
    config, pricing = load_settings(
        repo_root / "config" / "pipeline.yaml",
        repo_root / "config" / "pricing.yaml",
        [repo_root / "eval" / "profiles" / "expensive-model.yaml"],
        environ={},
    )
    assert config.generation.model_id == "amazon.nova-pro-v1:0"
    assert "amazon.nova-pro-v1:0" in pricing.models


# -- providers -------------------------------------------------------------------------------
def test_default_providers_are_offline():
    assert isinstance(build_embedder(PipelineConfig(), LocalConfig()), HashingEmbedder)
    assert isinstance(build_generator(LocalConfig(), environ={}), ExtractiveGenerator)


class FakeChatServer:
    """Records requests and replies like an OpenAI-compatible /chat/completions endpoint."""

    def __init__(self, status=200, payload=None):
        self.requests = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.requests.append({"path": self.path, "headers": dict(self.headers), "body": body})
                data = json.dumps(
                    payload
                    or {
                        "choices": [
                            {"message": {"role": "assistant", "content": " Keys rotate every 90 days [1]. "}}
                        ],
                        "usage": {"prompt_tokens": 42, "completion_tokens": 7},
                    }
                ).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()


def generate(generator):
    return generator.generate(
        question="When are keys rotated?",
        contexts=["Keys are rotated every 90 days."],
        system="sys",
        prompt="Context: ... Question: When are keys rotated?",
        max_tokens=64,
        temperature=0.0,
    )


def test_openai_compatible_generator_request_and_usage():
    with FakeChatServer() as fake:
        generator = build_generator(
            LocalConfig(
                generation_provider="openai-compatible", generation_base_url=fake.url, generation_model="m1"
            ),
            environ={"EVALGATE_LLM_API_KEY": "test-key-123"},
        )
        result = generate(generator)
    assert result.text == "Keys rotate every 90 days [1]."
    assert (result.input_tokens, result.output_tokens) == (42, 7)
    request = fake.requests[0]
    assert request["path"] == "/v1/chat/completions"
    assert request["body"]["model"] == "m1" and request["body"]["max_tokens"] == 64
    assert [m["role"] for m in request["body"]["messages"]] == ["system", "user"]
    assert request["headers"]["Authorization"] == "Bearer test-key-123"
    assert "test-key-123" not in repr(generator)


def test_ollama_provider_without_key_and_missing_usage():
    with FakeChatServer(payload={"choices": [{"message": {"content": "ok"}}]}) as fake:
        generator = build_generator(
            LocalConfig(generation_provider="ollama", generation_base_url=fake.url), environ={}
        )
        result = generate(generator)
    assert "Authorization" not in fake.requests[0]["headers"]
    assert result.text == "ok" and result.output_tokens >= 1 and result.input_tokens > 0


def test_generator_errors_are_reported():
    with (
        FakeChatServer(status=500, payload={"error": "boom"}) as fake,
        pytest.raises(RuntimeError, match="500"),
    ):
        generate(OpenAICompatibleGenerator(fake.url, "m"))
    with pytest.raises(RuntimeError, match="unreachable"):
        generate(OpenAICompatibleGenerator("http://127.0.0.1:9/v1", "m", timeout_s=2))
    with pytest.raises(ValueError):
        OpenAICompatibleGenerator("file:///etc/passwd", "m")


class FakeSentenceModel:
    class Tokenizer:
        def encode(self, text, add_special_tokens=False):
            return text.split()

    tokenizer = Tokenizer()

    def get_sentence_embedding_dimension(self):
        return 3

    def encode(self, texts, normalize_embeddings, convert_to_numpy):
        assert normalize_embeddings
        return [[1.0, 0.0, 0.0] if "key" in t else [0.0, 1.0, 0.0] for t in texts]


def test_sentence_transformer_embedder_with_injected_model():
    embedder = SentenceTransformerEmbedder("fake", model=FakeSentenceModel())
    assert embedder.dimensions == 3
    result = embedder.embed(["rotate the key now", "export"])
    assert result.vectors == [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]] and result.input_tokens == 5
    assert embedder.embed([]).vectors == []


def test_sentence_transformer_real_model_when_available():
    pytest.importorskip("sentence_transformers")
    import os

    if os.environ.get("EVALGATE_TEST_ST_MODEL") != "1":
        pytest.skip("set EVALGATE_TEST_ST_MODEL=1 to download and test a real model")
    embedder = SentenceTransformerEmbedder("sentence-transformers/all-MiniLM-L6-v2")
    result = embedder.embed(["encryption keys rotate", "keys are rotated every 90 days", "export as zip"])
    import numpy as np

    v = np.asarray(result.vectors)
    assert v.shape == (3, embedder.dimensions)
    assert v[0] @ v[1] > v[0] @ v[2]


# -- service -------------------------------------------------------------------------------
def make_rag(tmp_path, **local):
    config = PipelineConfig.from_mapping({"local": {"index_dir": str(tmp_path / "idx"), **local}})
    return LocalRag(config, None, environ={})


def test_sync_is_incremental_and_persistent(tmp_path):
    rag = make_rag(tmp_path)
    first = rag.sync(CORPUS)
    assert sorted(first.added) == ["export.md", "keys.md"] and first.chunks == len(rag.pipeline.store)
    assert (tmp_path / "idx" / "index.faiss").exists()

    reopened = make_rag(tmp_path)
    assert reopened.documents == ["export.md", "keys.md"] and reopened.chunk_count == first.chunks
    second = reopened.sync(CORPUS)
    assert second.unchanged == 2 and not second.added and not second.updated

    changed = {"keys.md": CORPUS["keys.md"] + " Rotation is automatic."}
    third = reopened.sync(changed)
    assert third.updated == ["keys.md"] and third.removed == ["export.md"]
    answer = reopened.answer("When are keys rotated?")
    assert answer.citations[0]["source"] == "keys.md" and "90 days" in answer.answer


def test_index_is_rebuilt_when_embedder_or_chunking_changes(tmp_path):
    make_rag(tmp_path).sync(CORPUS)
    config = PipelineConfig.from_mapping(
        {"embedding": {"dimensions": 32}, "local": {"index_dir": str(tmp_path / "idx")}}
    )
    rag = LocalRag(config, None, environ={})
    assert rag.chunk_count == 0
    report = rag.sync(CORPUS)
    assert report.rebuilt and sorted(report.added) == ["export.md", "keys.md"]

    config = PipelineConfig.from_mapping(
        {
            "embedding": {"dimensions": 32},
            "chunking": {"chunk_size": 50, "chunk_overlap": 5},
            "local": {"index_dir": str(tmp_path / "idx")},
        }
    )
    report = LocalRag(config, None, environ={}).sync(CORPUS)
    assert report.rebuilt and len(report.added) == 2


def test_memory_backend_and_describe(tmp_path):
    rag = make_rag(tmp_path, vector_store="memory")
    rag.sync(CORPUS)
    info = rag.describe()
    assert info["vector_store"] == "memory" and info["index_dir"] is None and info["documents"] == 2
    assert not (tmp_path / "idx").exists()


# -- eval harness against local mode -------------------------------------------------------
def test_eval_local_mode_passes_gate_like_mock(repo_root):
    from evalgate.cli import main

    out = repo_root / ".pytest-local-report"
    try:
        assert main(["run", "--mode", "local", "--out", str(out)]) == 0
        report = json.loads((out / "report.json").read_text())
        assert report["mode"] == "local" and report["passed"]
        assert report["baseline"]["recall_at_k"] == pytest.approx(report["metrics"]["recall_at_k"])
    finally:
        import shutil

        shutil.rmtree(out, ignore_errors=True)
    assert not (Path(repo_root) / ".local" / "should-not-exist").exists()
