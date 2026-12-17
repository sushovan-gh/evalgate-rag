"""Run one configuration of the pipeline on one dataset and write per-question results.

This is the unit every experiment is built from. It loads config/pipeline.yaml from --repo (the
repository under test, which may be a patched copy), applies a named track overlay and optional
--set overrides, ingests the dataset corpus in memory, answers every question and records
per-question metrics, estimated cost and latency. It imports the evalgate packages found on
PYTHONPATH, so running it with PYTHONPATH=<copy>/src evaluates the code in that copy.

Example:
    python -m experiments.evalrun --dataset golden --track st --out /tmp/run.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import sqlite3
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = ROOT / ".local" / "experiments" / "cache"
OLLAMA_URL = os.environ.get("EVALGATE_EXP_OLLAMA_URL", "http://127.0.0.1:11434/v1")

# Illustrative Bedrock price tier used to estimate the cost of each local LLM if it were served
# at a comparable on-demand rate. This is a pricing assumption, not a quality equivalence.
LLM_PRICE_TIER = {
    "qwen2.5:0.5b": "amazon.nova-micro-v1:0",
    "qwen2.5:1.5b": "amazon.nova-lite-v1:0",
    "qwen2.5:3b": "amazon.nova-lite-v1:0",
    "llama3.2:3b": "amazon.nova-lite-v1:0",
}

TRACKS: dict[str, dict[str, Any]] = {
    # Exactly what the CI eval gate runs: hashing embeddings, in-memory store, extractive answers.
    "mock": {},
    # The mock embedder and answers, but with the FAISS store (same exact inner-product search,
    # much faster than the pure-Python store on large corpora such as SciFact).
    "hash": {
        "local": {
            "embedding_provider": "hashing",
            "generation_provider": "extractive",
            "vector_store": "faiss",
        }
    },
    # Real sentence-transformers embeddings (model from local.embedding_model), FAISS, extractive.
    "st": {"local": {"embedding_provider": "sentence-transformers", "generation_provider": "extractive"}},
    # Real embeddings plus a local LLM through Ollama's OpenAI-compatible API.
    "llm": {
        "local": {
            "embedding_provider": "sentence-transformers",
            "generation_provider": "ollama",
            "generation_model": "qwen2.5:1.5b",
            "generation_base_url": OLLAMA_URL,
        }
    },
}


class CachingEmbedder:
    """Wraps an embedder with a SQLite cache for document chunks (queries are never cached, so
    query latency stays realistic). Cached vectors are exactly what the model returned."""

    def __init__(self, inner: Any, name: str) -> None:
        self.inner = inner
        self.dimensions = inner.dimensions
        self.caching = False
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        slug = hashlib.sha256(name.encode()).hexdigest()[:12]
        self._db = sqlite3.connect(CACHE_DIR / f"emb-{slug}.sqlite")
        self._db.execute("CREATE TABLE IF NOT EXISTS v (k TEXT PRIMARY KEY, vec TEXT)")

    def embed(self, texts: Sequence[str]) -> Any:
        if not self.caching:
            return self.inner.embed(texts)
        from evalgate_rag.embeddings import EmbeddingResult

        keys = [hashlib.sha256(t.encode()).hexdigest() for t in texts]
        found: dict[str, list[float]] = {}
        for k in keys:
            row = self._db.execute("SELECT vec FROM v WHERE k = ?", (k,)).fetchone()
            if row:
                found[k] = json.loads(row[0])
        missing = [i for i, k in enumerate(keys) if k not in found]
        if missing:
            fresh = self.inner.embed([texts[i] for i in missing])
            for i, vector in zip(missing, fresh.vectors, strict=True):
                found[keys[i]] = vector
                self._db.execute("INSERT OR REPLACE INTO v VALUES (?, ?)", (keys[i], json.dumps(vector)))
            self._db.commit()
        tokens = self.inner._count_tokens(texts) if hasattr(self.inner, "_count_tokens") else 0
        return EmbeddingResult(vectors=[found[k] for k in keys], input_tokens=tokens)


class CapturingTarget:
    """Pass-through target that keeps each Answer so a judge can see the retrieved contexts."""

    def __init__(self, pipeline: Any) -> None:
        self.pipeline = pipeline
        self.answers: list[Any] = []

    def answer(self, question: str, top_k: int | None = None) -> Any:
        # A local model server can drop a request (e.g. after reloading a model); retry twice.
        for attempt in range(3):
            try:
                result = self.pipeline.answer(question, top_k)
                break
            except RuntimeError:
                if attempt == 2:
                    raise
                time.sleep(10)
        self.answers.append(result)
        return result


def parse_sets(pairs: Sequence[str]) -> dict[str, Any]:
    """Turn ["a.b=1", "c=x"] into a nested mapping (values parsed as YAML scalars)."""
    out: dict[str, Any] = {}
    for pair in pairs:
        key, _, raw = pair.partition("=")
        node = out
        parts = key.split(".")
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = yaml.safe_load(raw)
    return out


def build_config(repo: Path, track: str, sets: dict[str, Any], price_by_model: bool = False) -> Any:
    """pipeline.yaml from repo + track overlay + sets. In the llm track the cost is estimated at the
    price tier of the track's default model, or of the model actually used when price_by_model."""
    from evalgate_rag.config import PipelineConfig, deep_merge

    data = yaml.safe_load((repo / "config/pipeline.yaml").read_text()) or {}
    data = deep_merge(data, TRACKS[track])
    if track == "llm":
        model = (deep_merge(data, sets) if price_by_model else data).get("local", {}).get("generation_model")
        data = deep_merge(
            data, {"generation": {"model_id": LLM_PRICE_TIER.get(model, "amazon.nova-lite-v1:0")}}
        )
    data = deep_merge(data, sets)
    return PipelineConfig.from_mapping(data)


def build_target(track: str, config: Any, pricing: Any) -> Any:
    if track == "mock":
        from evalgate.runner import build_pipeline

        return build_pipeline("mock", config, pricing), None
    from evalgate_rag.local.providers import SentenceTransformerEmbedder
    from evalgate_rag.local.service import LocalRag

    local = config.local
    embedder = None
    if local.embedding_provider == "sentence-transformers":
        embedder = CachingEmbedder(SentenceTransformerEmbedder(local.embedding_model), local.embedding_model)
    rag = LocalRag(config, pricing, persist=False, environ={}, embedder=embedder)
    return rag.pipeline, embedder


def run(
    *,
    repo: Path,
    dataset_name: str,
    track: str,
    sets: dict[str, Any],
    judge_model: str | None = None,
    price_by_model: bool = False,
    keep_answers: bool = True,
) -> dict[str, Any]:
    from evalgate.runner import run_eval
    from evalgate_rag.pricing import Pricing
    from experiments.datasets import load

    dataset = load(dataset_name)
    config = build_config(repo, track, sets, price_by_model)
    pricing = Pricing(yaml.safe_load((repo / "config/pricing.yaml").read_text()) or {})
    pipeline, embedder = build_target(track, config, pricing)

    started = time.perf_counter()
    if embedder is not None:
        embedder.caching = True
    for source, text in dataset.corpus.items():
        pipeline.ingest(source, text)
    if embedder is not None:
        embedder.caching = False
    ingest_s = time.perf_counter() - started

    target = CapturingTarget(pipeline)
    started = time.perf_counter()
    result = run_eval(
        examples=dataset.examples, corpus=None, config=config, pricing=pricing, mode=track, target=target
    )
    query_s = time.perf_counter() - started

    judged: list[dict[str, float] | None] = [None] * len(result.examples)
    judge_errors = 0
    judge_s = 0.0
    if judge_model:
        from evalgate.judge import OpenAICompatibleJudge

        judge = OpenAICompatibleJudge(OLLAMA_URL, judge_model)
        started = time.perf_counter()
        for i, (example, answer) in enumerate(zip(dataset.examples, target.answers, strict=True)):
            try:
                judged[i] = judge.score(
                    question=example.question,
                    answer=answer.answer,
                    reference=example.reference_answer,
                    contexts=answer.contexts,
                )
            except (ValueError, KeyError, RuntimeError):
                judge_errors += 1
        judge_s = time.perf_counter() - started

    examples = [
        {
            "id": r.id,
            "scores": r.scores,
            "judge": judged[i],
            "cost_usd": r.cost_usd,
            "latency_ms": round(r.latency_ms, 2),
            "usage": r.usage,
            "retrieved": r.retrieved_sources,
            "relevant": r.relevant_sources,
            **({"answer": r.answer} if keep_answers else {}),
        }
        for i, r in enumerate(result.examples)
    ]
    metrics = dict(result.metrics)
    if judge_model:
        valid = [j for j in judged if j]
        for name in ("faithfulness", "answer_relevance"):
            metrics[f"judge_{name}"] = round(sum(j[name] for j in valid) / len(valid), 4) if valid else None
        metrics["judge_errors"] = judge_errors
    latencies = sorted(e["latency_ms"] for e in examples)
    metrics["p50_latency_ms"] = latencies[len(latencies) // 2]
    metrics["mean_latency_ms"] = round(sum(latencies) / len(latencies), 2)
    return {
        "meta": {
            "dataset": dataset.name,
            "dataset_has_answers": dataset.has_answers,
            "questions": len(dataset.examples),
            "documents": len(dataset.corpus),
            "track": track,
            "sets": sets,
            "config": result.config,
            "config_fingerprint": result.config_fingerprint,
            "judge_model": judge_model,
            "timings_s": {
                "ingest": round(ingest_s, 2),
                "queries": round(query_s, 2),
                "judge": round(judge_s, 2),
            },
            "python": sys.version.split()[0],
            "machine": platform.machine(),
            "cpus": os.cpu_count(),
        },
        "metrics": metrics,
        "examples": examples,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", type=Path, default=ROOT)
    parser.add_argument("--dataset", default="golden")
    parser.add_argument("--track", choices=sorted(TRACKS), default="st")
    parser.add_argument("--set", dest="sets", action="append", default=[], help="dotted.key=value override")
    parser.add_argument("--judge", default=None, help="Ollama model used as LLM judge")
    parser.add_argument(
        "--price-by-model", action="store_true", help="llm track: price at the used model's tier"
    )
    parser.add_argument("--no-answers", action="store_true", help="omit answer text from the output")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    output = run(
        repo=args.repo.resolve(),
        dataset_name=args.dataset,
        track=args.track,
        sets=parse_sets(args.sets),
        judge_model=args.judge,
        price_by_model=args.price_by_model,
        keep_answers=not args.no_answers,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(output, indent=1))
    m = output["metrics"]
    print(
        f"{args.dataset}/{args.track}: recall={m['recall_at_k']} mrr={m['mrr']} faith={m['faithfulness']} "
        f"rel={m['answer_relevance']} cost={m['cost_per_query_usd']} t={output['meta']['timings_s']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
