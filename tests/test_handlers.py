import base64
import io
import json

from evalgate_rag.config import PipelineConfig
from evalgate_rag.embeddings import HashingEmbedder
from evalgate_rag.generation import ExtractiveGenerator
from evalgate_rag.handlers import ingest, query
from evalgate_rag.pipeline import RagPipeline
from evalgate_rag.vectorstores import InMemoryVectorStore

from .test_pipeline_and_pricing import PRICING


def pipeline():
    return RagPipeline(
        PipelineConfig(), HashingEmbedder(64), InMemoryVectorStore(), ExtractiveGenerator(), PRICING
    )


def api_event(body, b64=False):
    raw = json.dumps(body) if not isinstance(body, str) else body
    if b64:
        raw = base64.b64encode(raw.encode()).decode()
    return {"body": raw, "isBase64Encoded": b64}


def test_query_validation_errors():
    for body in [
        {},
        {"question": ""},
        {"question": "x" * 3000},
        {"question": "q", "top_k": 0},
        "not json",
        "[1]",
    ]:
        response = query.handler(api_event(body), pipeline=pipeline())
        assert response["statusCode"] == 400, body


def test_query_success_returns_answer_and_fingerprint(capsys):
    p = pipeline()
    p.ingest("keys.md", "# Keys\n\nEncryption keys are rotated every 90 days.")
    response = query.handler(api_event({"question": "When are keys rotated?"}, b64=True), pipeline=p)
    assert response["statusCode"] == 200
    body = json.loads(response["body"])
    assert "90 days" in body["answer"]
    assert body["config_fingerprint"] == p.config.fingerprint()
    emf = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert emf["_aws"]["CloudWatchMetrics"][0]["Namespace"] == "EvalGateRAG"


def test_query_internal_errors_are_not_leaked():
    class Boom(RagPipeline):
        def answer(self, *a, **k):
            raise RuntimeError("secret detail")

    p = Boom(PipelineConfig(), HashingEmbedder(8), InMemoryVectorStore(), ExtractiveGenerator())
    response = query.handler(api_event({"question": "q"}), pipeline=p)
    assert response["statusCode"] == 500 and "secret" not in response["body"]


class FakeS3:
    class exceptions:  # mimics the boto3 client attribute
        class NoSuchKey(Exception):
            pass

    def __init__(self, objects):
        self.objects = dict(objects)

    def get_object(self, Bucket, Key):
        if Key not in self.objects:
            raise self.exceptions.NoSuchKey(Key)
        return {"Body": io.BytesIO(self.objects[Key])}

    def put_object(self, Bucket, Key, Body, ContentType):
        self.objects[Key] = Body

    def delete_object(self, Bucket, Key):
        self.objects.pop(Key, None)


def s3_record(key, event="ObjectCreated:Put", size=10):
    return {"eventName": event, "s3": {"bucket": {"name": "b"}, "object": {"key": key, "size": size}}}


def test_ingest_decodes_event_key_and_writes_manifest():
    p = pipeline()
    long_doc = ("# Doc\n\n" + " ".join(f"word{i}" for i in range(400))).encode()
    s3 = FakeS3({"docs/my notes.md": long_doc})
    result = ingest.process_record(s3_record("docs/my+notes.md"), s3, p)  # S3 URL-encodes keys
    assert result["action"] == "indexed" and result["vectors"] > 1
    manifest = json.loads(s3.objects["manifests/docs/my notes.md.json"])
    assert len(manifest["keys"]) == result["vectors"] == len(p.store)


def test_ingest_reupload_shorter_and_delete():
    p = pipeline()
    s3 = FakeS3({"docs/a.md": ("# Doc\n\n" + "x " * 400).encode()})
    first = ingest.process_record(s3_record("docs/a.md"), s3, p)
    s3.objects["docs/a.md"] = b"# Doc\n\nshort body"
    second = ingest.process_record(s3_record("docs/a.md"), s3, p)
    assert second["vectors"] == 1 and second["stale_removed"] == first["vectors"] - 1
    assert len(p.store) == 1
    deleted = ingest.process_record(s3_record("docs/a.md", "ObjectRemoved:Delete"), s3, p)
    assert deleted == {"key": "docs/a.md", "action": "deleted", "vectors": 1}
    assert len(p.store) == 0 and "manifests/docs/a.md.json" not in s3.objects


def test_ingest_skips_unsupported_and_large():
    p = pipeline()
    s3 = FakeS3({})
    assert ingest.process_record(s3_record("docs/a.pdf"), s3, p)["action"] == "skipped"
    big = s3_record("docs/a.md", size=ingest.MAX_OBJECT_BYTES + 1)
    assert ingest.process_record(big, s3, p)["reason"] == "object too large"


def test_query_include_context_returns_passages():
    p = pipeline()
    p.ingest("keys.md", "# Keys\n\nEncryption keys are rotated every 90 days.")
    body = json.loads(query.handler(api_event({"question": "When are keys rotated?"}), pipeline=p)["body"])
    assert "contexts" not in body
    body = json.loads(
        query.handler(api_event({"question": "When are keys rotated?", "include_context": True}), pipeline=p)[
            "body"
        ]
    )
    assert len(body["contexts"]) == len(body["citations"]) and "90 days" in body["contexts"][0]
    bad = query.handler(api_event({"question": "q", "include_context": "yes"}), pipeline=p)
    assert bad["statusCode"] == 400
