"""Markdown (PR comment / job summary) and JSON rendering of an eval run."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import asdict
from typing import Any

from .gate import Check
from .runner import RunResult

COMMENT_MARKER = "<!-- evalgate-report -->"

LABELS = {
    "recall_at_k": "Recall@k",
    "mrr": "MRR",
    "faithfulness": "Faithfulness",
    "answer_relevance": "Answer relevance",
    "cost_per_query_usd": "Cost / query (USD)",
}


def _fmt(metric: str, value: float) -> str:
    if metric.endswith("_usd"):
        return f"${value:.6f}"
    return f"{value:.3f}"


def _delta(metric: str, value: float, baseline: dict[str, float] | None) -> str:
    if not baseline or metric not in baseline:
        return "-"
    base = baseline[metric]
    diff = value - base
    if metric.endswith("_usd"):
        pct = (diff / base * 100) if base else 0.0
        return f"{pct:+.1f}%"
    return f"{diff:+.3f}"


def render_markdown(
    result: RunResult,
    checks: Sequence[Check],
    baseline: dict[str, float] | None,
    worst: int = 5,
) -> str:
    passed = all(c.passed for c in checks)
    verdict = "✅ **Eval gate passed**" if passed else "❌ **Eval gate failed**"
    lines = [
        COMMENT_MARKER,
        "## evalgate report",
        "",
        f"{verdict} · mode `{result.mode}` · {len(result.examples)} golden questions · "
        f"config `{result.config_fingerprint}`",
        "",
        "| Metric | Value | Baseline Δ | Gate | Status |",
        "|---|---:|---:|---|:---:|",
    ]
    by_metric: dict[str, list[Check]] = {}
    for check in checks:
        by_metric.setdefault(check.metric, []).append(check)
    for metric, label in LABELS.items():
        value = result.metrics.get(metric)
        if value is None:
            continue
        metric_checks = by_metric.get(metric, [])
        rules = "<br>".join(f"{c.kind} {c.comparator} {_fmt(metric, c.limit)}" for c in metric_checks)
        status = "-" if not metric_checks else ("✅" if all(c.passed for c in metric_checks) else "❌")
        lines.append(
            f"| {label} | {_fmt(metric, value)} | {_delta(metric, value, baseline)} | "
            f"{rules or '-'} | {status} |"
        )

    pipeline = result.config
    lines += [
        "",
        "<details><summary>Cost model and pipeline settings</summary>",
        "",
        f"- Generation model: `{pipeline['generation']['model_id']}` · "
        f"embedding model: `{pipeline['embedding']['model_id']}` ({pipeline['embedding']['dimensions']}d)",
        f"- Chunking: {pipeline['chunking']['chunk_size']} words, "
        f"{pipeline['chunking']['chunk_overlap']} overlap · top_k {pipeline['retrieval']['top_k']}",
        f"- Avg tokens / query: {result.metrics['avg_input_tokens']} in, "
        f"{result.metrics['avg_output_tokens']} out",
        f"- Estimated cost per 1,000 queries: ${result.metrics['cost_per_1k_queries_usd']:.4f}",
    ]
    for part, value in result.cost_breakdown.items():
        if part != "total_usd":
            lines.append(f"  - {part.removesuffix('_usd').replace('_', ' ')}: ${value:.8f} / query")
    if result.mode == "local" and pipeline.get("local"):
        local = pipeline["local"]
        lines.append(
            f"- Local providers: {local['vector_store']} store · {local['embedding_provider']} embeddings · "
            f"{local['generation_provider']} generation (cost is the AWS estimate for the models above)",
        )
    lines += ["", "</details>", ""]

    ranked = sorted(
        result.examples, key=lambda e: (e.scores["recall_at_k"] + e.scores["answer_relevance"], e.id)
    )[:worst]
    if ranked:
        lines += [
            "<details><summary>Lowest-scoring questions</summary>",
            "",
            "| ID | Question | Recall@k | Relevance | Retrieved |",
            "|---|---|---:|---:|---|",
        ]
        for e in ranked:
            question = e.question.replace("|", "\\|")
            lines.append(
                f"| `{e.id}` | {question} | {e.scores['recall_at_k']:.2f} | "
                f"{e.scores['answer_relevance']:.2f} | {', '.join(e.retrieved_sources[:3])} |"
            )
        lines += ["", "</details>", ""]

    failed = [c for c in checks if not c.passed]
    if failed:
        lines.append("**Failing checks**")
        lines.append("")
        for c in failed:
            extra = f" ({c.detail})" if c.detail else ""
            lines.append(
                f"- `{c.metric}` {c.kind}: {_fmt(c.metric, c.value)} is not "
                f"{c.comparator} {_fmt(c.metric, c.limit)}{extra}"
            )
        lines.append("")
    return "\n".join(lines)


def to_json(
    result: RunResult, checks: Sequence[Check], baseline: dict[str, float] | None = None
) -> dict[str, Any]:
    return {
        "passed": all(c.passed for c in checks),
        "mode": result.mode,
        "config_fingerprint": result.config_fingerprint,
        "config": result.config,
        "metrics": result.metrics,
        "baseline": baseline,
        "cost_breakdown": result.cost_breakdown,
        "checks": [c.to_dict() for c in checks],
        "examples": [asdict(e) for e in result.examples],
    }


def dumps(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=2, sort_keys=False) + "\n"
