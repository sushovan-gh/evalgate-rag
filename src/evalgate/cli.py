"""Command-line entry point.

    evalgate run                       # offline mock mode, no AWS credentials needed
    evalgate run --mode live --judge   # real Bedrock models + LLM-as-judge
    evalgate run --mode local          # local providers from pipeline.yaml (FAISS, Ollama, ...)
    evalgate run --api-url https://... # evaluate a deployed stack
    evalgate run --api-url http://127.0.0.1:8080 --no-sign   # evaluate the local API
    evalgate run --profile eval/profiles/degraded-retrieval.yaml   # simulate a bad change

Exit codes: 0 gate passed, 1 gate failed, 2 configuration or runtime error.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import yaml

from evalgate_rag.config import PipelineConfig, deep_merge
from evalgate_rag.pricing import Pricing

from .dataset import load_corpus, load_golden
from .gate import evaluate_gate
from .report import dumps, render_markdown, to_json
from .runner import HttpApiTarget, run_eval

GATED_METRICS = ("recall_at_k", "mrr", "faithfulness", "answer_relevance", "cost_per_query_usd")


def _load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text()) or {}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="evalgate", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="Run the golden dataset and apply the gate")
    run.add_argument(
        "--mode", choices=["mock", "local", "live"], default=os.environ.get("EVALGATE_MODE", "mock")
    )
    run.add_argument("--config", type=Path, default=Path("config/pipeline.yaml"))
    run.add_argument("--pricing", type=Path, default=Path("config/pricing.yaml"))
    run.add_argument("--dataset", type=Path, default=Path("eval/golden.jsonl"))
    run.add_argument("--corpus", type=Path, default=Path("eval/corpus"))
    run.add_argument("--thresholds", type=Path, default=Path("eval/thresholds.yaml"))
    run.add_argument("--baseline", type=Path, default=Path("eval/baseline.json"))
    run.add_argument(
        "--profile",
        type=Path,
        action="append",
        default=[],
        help="YAML overrides merged into the pipeline config (repeatable)",
    )
    run.add_argument("--api-url", help="Evaluate a deployed HTTP API instead of an in-process pipeline")
    run.add_argument("--no-sign", action="store_true", help="Do not SigV4-sign --api-url requests")
    run.add_argument("--judge", action="store_true", help="Use an LLM-as-judge (live mode only)")
    run.add_argument("--judge-model", default="amazon.nova-pro-v1:0")
    run.add_argument("--out", type=Path, default=Path("reports"))
    run.add_argument(
        "--update-baseline", action="store_true", help="Write gated metrics to --baseline after a passing run"
    )
    run.add_argument("--no-gate", action="store_true", help="Report only; always exit 0")
    return parser


def cmd_run(args: argparse.Namespace) -> int:
    raw_config = _load_yaml(args.config)
    for profile in args.profile:
        raw_config = deep_merge(raw_config, _load_yaml(profile))
    config = PipelineConfig.from_mapping(raw_config)
    pricing = Pricing(_load_yaml(args.pricing))
    thresholds = _load_yaml(args.thresholds)
    baseline = json.loads(args.baseline.read_text()) if args.baseline.exists() else None
    examples = load_golden(args.dataset)

    judge = None
    if args.judge:
        if args.mode != "live" and not args.api_url:
            print("--judge requires --mode live or --api-url", file=sys.stderr)
            return 2
        from .judge import BedrockJudge

        judge = BedrockJudge(args.judge_model)

    target = None
    corpus = None
    if args.api_url:
        target = HttpApiTarget(args.api_url, os.environ.get("AWS_REGION", "us-east-1"), not args.no_sign)
    else:
        corpus = load_corpus(args.corpus)

    result = run_eval(
        examples=examples,
        corpus=corpus,
        config=config,
        pricing=pricing,
        mode=args.mode,
        judge=judge,
        target=target,
    )
    checks = evaluate_gate(result.metrics, thresholds, baseline)
    passed = all(c.passed for c in checks)

    args.out.mkdir(parents=True, exist_ok=True)
    markdown = render_markdown(result, checks, baseline)
    (args.out / "report.md").write_text(markdown)
    (args.out / "report.json").write_text(dumps(to_json(result, checks, baseline)))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(markdown + "\n")
    print(markdown)

    if args.update_baseline:
        if not passed:
            print("Refusing to update the baseline from a failing run.", file=sys.stderr)
            return 1
        args.baseline.write_text(dumps({k: result.metrics[k] for k in GATED_METRICS}))
        print(f"Baseline updated: {args.baseline}")

    if args.no_gate:
        return 0
    return 0 if passed else 1


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "run":
            return cmd_run(args)
    except (OSError, ValueError, KeyError, ImportError, RuntimeError) as error:
        print(f"evalgate: error: {error}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())
