"""Phase 1 baselines, phase 3 sweeps and gate runtime measurements.

    python -m experiments.sweep grid       # embedder x chunk size x top-k, extractive answers
    python -m experiments.sweep llm        # local LLMs (Ollama) with an LLM judge
    python -m experiments.sweep runtime    # wall-clock time of the gate CLI per mode

Results go to experiments/results/phase3/ (one JSON per run without answer text, plus CSVs).
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from experiments.evalrun import run

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments" / "results" / "phase3"

EMBEDDERS = {
    "hashing-512": ("hash", None),
    "paraphrase-MiniLM-L3-v2": ("st", "sentence-transformers/paraphrase-MiniLM-L3-v2"),
    "all-MiniLM-L6-v2": ("st", "sentence-transformers/all-MiniLM-L6-v2"),
    "bge-small-en-v1.5": ("st", "BAAI/bge-small-en-v1.5"),
}
CHUNK_SIZES = [60, 120, 240]
TOP_KS = [1, 2, 4, 8]
DATASETS = ["golden", "squad", "scifact"]
LLMS = ["qwen2.5:0.5b", "qwen2.5:1.5b", "llama3.2:3b"]
JUDGE = "qwen2.5:3b"
ROW_FIELDS = [
    "dataset",
    "embedder",
    "generator",
    "chunk_size",
    "chunk_overlap",
    "top_k",
    "recall_at_k",
    "mrr",
    "faithfulness",
    "answer_relevance",
    "judge_faithfulness",
    "judge_answer_relevance",
    "judge_errors",
    "cost_per_query_usd",
    "avg_input_tokens",
    "avg_output_tokens",
    "p50_latency_ms",
    "p95_latency_ms",
    "mean_latency_ms",
    "ingest_s",
    "queries_s",
    "judge_s",
]


def row(result: dict[str, Any], embedder: str, generator: str) -> dict[str, Any]:
    m, meta = result["metrics"], result["meta"]
    chunking = meta["config"]["chunking"]
    out = {
        "dataset": meta["dataset"],
        "embedder": embedder,
        "generator": generator,
        "chunk_size": chunking["chunk_size"],
        "chunk_overlap": chunking["chunk_overlap"],
        "top_k": meta["config"]["retrieval"]["top_k"],
        "ingest_s": meta["timings_s"]["ingest"],
        "queries_s": meta["timings_s"]["queries"],
        "judge_s": meta["timings_s"]["judge"],
    }
    for field in ROW_FIELDS:
        if field not in out:
            out[field] = m.get(field)
    if not meta["dataset_has_answers"]:
        for field in ("faithfulness", "answer_relevance"):
            out[field] = None  # no reference answers (retrieval-only benchmark)
    return out


def save(name: str, result: dict[str, Any]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "runs").mkdir(exist_ok=True)
    (OUT / "runs" / f"{name}.json").write_text(json.dumps(result, indent=1))


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=ROW_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def grid(datasets: list[str]) -> None:
    path = OUT / "grid.csv"
    rows: list[dict[str, Any]] = list(csv.DictReader(path.open())) if path.exists() else []
    for dataset in datasets:
        for label, (track, model) in EMBEDDERS.items():
            for size in CHUNK_SIZES:
                for k in TOP_KS:
                    sets: dict[str, Any] = {
                        "chunking": {"chunk_size": size, "chunk_overlap": size // 4},
                        "retrieval": {"top_k": k},
                    }
                    if model:
                        sets["local"] = {"embedding_model": model}
                    name = f"grid-{dataset}-{label}-c{size}-k{k}"
                    if (OUT / "runs" / f"{name}.json").exists():
                        continue  # resume: already measured
                    result = run(repo=ROOT, dataset_name=dataset, track=track, sets=sets, keep_answers=False)
                    save(name, result)
                    rows.append(row(result, label, "extractive"))
                    m = result["metrics"]
                    print(
                        f"{name}: recall={m['recall_at_k']} mrr={m['mrr']} cost={m['cost_per_query_usd']}",
                        flush=True,
                    )
                    write_csv(OUT / "grid.csv", rows)


def llm(datasets: list[str], models: list[str]) -> None:
    path = OUT / "llm.csv"
    rows: list[dict[str, Any]] = list(csv.DictReader(path.open())) if path.exists() else []
    done = {(r["dataset"], r["generator"]) for r in rows}
    for dataset in datasets:
        label = {"squad100": "squad-300-100", "squad": "squad-300", "scifact": "scifact-300"}.get(
            dataset, dataset
        )
        for model in models:
            if (label, model) in done:
                continue
            result = run(
                repo=ROOT,
                dataset_name=dataset,
                track="llm",
                sets={"local": {"generation_model": model}},
                judge_model=JUDGE,
                price_by_model=True,
                keep_answers=True,
            )
            save(f"llm-{dataset}-{model.replace(':', '_')}", result)
            rows.append(row(result, "all-MiniLM-L6-v2", model))
            m = result["metrics"]
            print(
                f"llm {dataset} {model}: {json.dumps({k: m.get(k) for k in ROW_FIELDS if k in m})}",
                flush=True,
            )
            write_csv(OUT / "llm.csv", rows)
        # Extractive reference with the same retriever, also judged.
        if (label, "extractive") in done:
            continue
        result = run(
            repo=ROOT, dataset_name=dataset, track="st", sets={}, judge_model=JUDGE, keep_answers=True
        )
        save(f"llm-{dataset}-extractive", result)
        rows.append(row(result, "all-MiniLM-L6-v2", "extractive"))
        write_csv(OUT / "llm.csv", rows)


def runtime(repeats: int) -> None:
    """Wall-clock seconds of 'evalgate run' on the golden set, as a CI job would invoke it."""
    modes = {
        "mock": ({}, ["--mode", "mock"]),
        "local-st-extractive": (
            {"EVALGATE_EMBEDDING_PROVIDER": "sentence-transformers"},
            ["--mode", "local"],
        ),
        "local-st-ollama-qwen2.5-1.5b": (
            {
                "EVALGATE_EMBEDDING_PROVIDER": "sentence-transformers",
                "EVALGATE_GENERATION_PROVIDER": "ollama",
                "EVALGATE_LLM_MODEL": "qwen2.5:1.5b",
                "EVALGATE_LLM_BASE_URL": "http://127.0.0.1:11434/v1",
            },
            ["--mode", "local"],
        ),
    }
    records = []
    for name, (extra_env, args) in modes.items():
        for i in range(repeats):
            env = {**os.environ, **extra_env}
            started = time.perf_counter()
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "evalgate",
                    "run",
                    *args,
                    "--no-gate",
                    "--out",
                    str(ROOT / ".local" / "experiments" / "runtime" / name),
                ],
                cwd=ROOT,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            seconds = time.perf_counter() - started
            records.append(
                {"mode": name, "repeat": i, "seconds": round(seconds, 2), "exit_code": proc.returncode}
            )
            print(records[-1], flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "gate_runtime.json").write_text(json.dumps(records, indent=1))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Phase 1/3 sweeps")
    parser.add_argument("what", choices=["grid", "llm", "runtime"])
    parser.add_argument("--datasets", default="")
    parser.add_argument("--models", default=",".join(LLMS))
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args(argv)
    if args.what == "grid":
        grid([d for d in (args.datasets or ",".join(DATASETS)).split(",") if d])
    elif args.what == "llm":
        llm([d for d in (args.datasets or "golden,squad100").split(",") if d], args.models.split(","))
    else:
        runtime(args.repeats)
    return 0


if __name__ == "__main__":
    sys.exit(main())
