"""Runs the golden dataset through the RAG pipeline and aggregates metrics."""

from __future__ import annotations

import json
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import urlparse

from evalgate_rag.config import PipelineConfig
from evalgate_rag.embeddings import BedrockEmbedder, HashingEmbedder
from evalgate_rag.generation import BedrockGenerator, ExtractiveGenerator
from evalgate_rag.pipeline import Answer, RagPipeline
from evalgate_rag.pricing import Pricing, Usage
from evalgate_rag.vectorstores import InMemoryVectorStore

from . import metrics as m
from .dataset import GoldenExample


@dataclass
class ExampleResult:
    id: str
    question: str
    answer: str
    retrieved_sources: list[str]
    relevant_sources: list[str]
    scores: dict[str, float]
    usage: dict[str, int]
    cost_usd: float
    latency_ms: float


@dataclass
class RunResult:
    mode: str
    config_fingerprint: str
    config: dict[str, Any]
    metrics: dict[str, float]
    cost_breakdown: dict[str, float]
    examples: list[ExampleResult] = field(default_factory=list)


def build_pipeline(mode: str, config: PipelineConfig, pricing: Pricing) -> RagPipeline:
    if mode == "mock":
        embedder: Any = HashingEmbedder(config.embedding.dimensions)
        generator: Any = ExtractiveGenerator()
    elif mode == "live":
        embedder = BedrockEmbedder(config.embedding.model_id, config.embedding.dimensions)
        generator = BedrockGenerator(config.generation.model_id)
    else:
        raise ValueError(f"Unsupported mode {mode!r}")
    return RagPipeline(config, embedder, InMemoryVectorStore(), generator, pricing)


class HttpApiTarget:
    """Evaluates an already deployed stack through its HTTP API (SigV4-signed when IAM auth is on)."""

    def __init__(self, url: str, region: str, sign: bool = True) -> None:
        self.url = url.rstrip("/") + "/query" if not url.rstrip("/").endswith("/query") else url
        self.region = region
        self.sign = sign

    def answer(self, question: str) -> Answer:
        body = json.dumps({"question": question}).encode()
        headers = {"Content-Type": "application/json"}
        if self.sign:
            import boto3
            from botocore.auth import SigV4Auth
            from botocore.awsrequest import AWSRequest

            request = AWSRequest(method="POST", url=self.url, data=body, headers=headers)
            SigV4Auth(boto3.Session().get_credentials(), "execute-api", self.region).add_auth(request)
            headers = dict(request.headers.items())
        if urlparse(self.url).scheme != "https":
            raise ValueError("API URL must use https")
        req = urllib.request.Request(self.url, data=body, headers=headers, method="POST")  # noqa: S310
        with urllib.request.urlopen(req, timeout=60) as response:  # noqa: S310 - https enforced above
            payload = json.loads(response.read())
        usage = payload.get("usage", {})
        return Answer(
            question=question,
            answer=payload.get("answer", ""),
            citations=payload.get("citations", []),
            contexts=[],  # the API does not return passage text; faithfulness needs the judge
            usage=Usage(**{k: int(v) for k, v in usage.items()}),
            cost=payload.get("cost_usd", {}),
            latency_ms=float(payload.get("latency_ms", 0.0)),
        )


def run_eval(
    *,
    examples: Sequence[GoldenExample],
    corpus: dict[str, str] | None,
    config: PipelineConfig,
    pricing: Pricing,
    mode: str = "mock",
    judge: Any | None = None,
    target: Any | None = None,
) -> RunResult:
    if target is None:
        pipeline = build_pipeline(mode, config, pricing)
        for source, text in (corpus or {}).items():
            pipeline.ingest(source, text)
        target = pipeline

    k = config.retrieval.top_k
    results: list[ExampleResult] = []
    cost_parts: dict[str, list[float]] = {}
    for example in examples:
        answer = target.answer(example.question)
        # Sources are compared by file name, so `docs/faq.md` in a deployed bucket matches `faq.md`.
        retrieved = list(dict.fromkeys(PurePosixPath(s).name for s in answer.retrieved_sources))
        scores = {
            "recall_at_k": m.recall_at_k(retrieved, example.relevant_sources, k),
            "mrr": m.reciprocal_rank(retrieved, example.relevant_sources),
            "faithfulness": m.faithfulness(answer.answer, answer.contexts),
            "answer_relevance": m.answer_relevance(answer.answer, example.reference_answer),
        }
        if judge is not None:
            scores.update(
                judge.score(
                    question=example.question,
                    answer=answer.answer,
                    reference=example.reference_answer,
                    contexts=answer.contexts,
                )
            )
        for part, value in answer.cost.items():
            cost_parts.setdefault(part, []).append(value)
        results.append(
            ExampleResult(
                id=example.id,
                question=example.question,
                answer=answer.answer,
                retrieved_sources=retrieved,
                relevant_sources=example.relevant_sources,
                scores={name: round(v, 4) for name, v in scores.items()},
                usage=vars(answer.usage),
                cost_usd=answer.cost.get("total_usd", 0.0),
                latency_ms=answer.latency_ms,
            )
        )

    aggregate = {
        name: round(m.mean([r.scores[name] for r in results]), 4)
        for name in ("recall_at_k", "mrr", "faithfulness", "answer_relevance")
    }
    costs = [r.cost_usd for r in results]
    aggregate["cost_per_query_usd"] = round(m.mean(costs), 8)
    aggregate["cost_per_1k_queries_usd"] = round(m.mean(costs) * 1000, 4)
    aggregate["avg_input_tokens"] = round(m.mean([r.usage["input_tokens"] for r in results]), 1)
    aggregate["avg_output_tokens"] = round(m.mean([r.usage["output_tokens"] for r in results]), 1)
    aggregate["p95_latency_ms"] = round(m.percentile([r.latency_ms for r in results], 95), 1)

    return RunResult(
        mode=mode if target is None or isinstance(target, RagPipeline) else "api",
        config_fingerprint=config.fingerprint(),
        config=config.to_dict(),
        metrics=aggregate,
        cost_breakdown={part: round(m.mean(v), 8) for part, v in cost_parts.items()},
        examples=results,
    )
