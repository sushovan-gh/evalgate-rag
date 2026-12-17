"""Turn raw experiment results into tables, CSVs and figures.

    python -m experiments.analyze

Reads experiments/results/phase2 and experiments/results/phase3, writes
experiments/results/phase2_summary.{csv,json}, experiments/results/tables.md and the figures in
experiments/figures/. Gate verdicts use evalgate.gate.evaluate_gate with:

* golden set: the committed eval/thresholds.yaml (absolute floors plus regression limits);
* SQuAD subset: experiments/configs/thresholds-squad.yaml (regression limits only);
* baseline: the unchanged repository measured with the same track and dataset (run base-r1).

It also reports a significance-aware variant: a change fails when the paired-bootstrap 95% CI of
a quality metric's per-question delta lies entirely below zero, or estimated cost rises >15%.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import yaml

from evalgate.gate import evaluate_gate
from evalgate.stats import bootstrap_ci, paired_delta_ci, significant_drop

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "experiments" / "results"
FIGURES = ROOT / "experiments" / "figures"
QUALITY = ["recall_at_k", "mrr", "faithfulness", "answer_relevance"]
GATED = [*QUALITY, "cost_per_query_usd"]
CI_CHECKS = ["ruff_check", "ruff_format", "pytest_unit", "terraform_fmt", "terraform_validate"]
# Tests in the repository's own suite that run the eval harness over the golden set (a snapshot
# test of the committed baseline and two "the default config passes the gate" tests). They are
# part of the eval-gate machinery, so they are reported separately from the unit tests.
EVAL_EMBEDDED_TESTS = {
    "tests/test_eval_harness.py::test_cli_mock_run_passes_and_writes_reports",
    "tests/test_eval_harness.py::test_committed_baseline_matches_current_mock_run",
    "tests/test_local_mode.py::test_eval_local_mode_passes_gate_like_mock",
}
SEED = 0
N_BOOT = 2000


def thresholds_for(dataset: str) -> dict[str, Any]:
    path = ROOT / (
        "eval/thresholds.yaml" if dataset == "golden" else "experiments/configs/thresholds-squad.yaml"
    )
    return yaml.safe_load(path.read_text())


def load_phase2() -> dict[str, dict[str, Any]]:
    runs: dict[str, dict[str, Any]] = {}
    for directory in sorted((RESULTS / "phase2").iterdir()):
        if not (directory / "meta.json").exists():
            continue
        entry = {"meta": json.loads((directory / "meta.json").read_text()), "evals": {}}
        for path in directory.glob("*-*.json"):
            if path.name != "meta.json":
                entry["evals"][path.stem] = json.loads(path.read_text())
        runs[directory.name] = entry
    return runs


def per_question(run: dict[str, Any], metric: str) -> list[float]:
    if metric == "cost_per_query_usd":
        return [e["cost_usd"] for e in run["examples"]]
    return [e["scores"][metric] for e in run["examples"]]


def gate_verdict(run: dict[str, Any], base: dict[str, Any], dataset: str) -> tuple[bool, list[str]]:
    baseline = {k: base["metrics"][k] for k in GATED}
    checks = evaluate_gate(run["metrics"], thresholds_for(dataset), baseline)
    failed = sorted({f"{c.metric}:{c.kind}" for c in checks if not c.passed})
    return not failed, failed


def stat_verdict(run: dict[str, Any], base: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
    deltas: dict[str, Any] = {}
    failed = False
    for metric in QUALITY:
        interval = paired_delta_ci(per_question(run, metric), per_question(base, metric), N_BOOT, seed=SEED)
        deltas[metric] = {
            "delta": round(interval.mean, 4),
            "low": round(interval.low, 4),
            "high": round(interval.high, 4),
        }
        failed |= significant_drop(interval)
    base_cost = base["metrics"]["cost_per_query_usd"]
    pct = (run["metrics"]["cost_per_query_usd"] - base_cost) / base_cost * 100
    deltas["cost_pct"] = round(pct, 2)
    failed |= pct > 15
    return not failed, deltas


def summarize_phase2(runs: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    base = runs["base-r1"]
    rows = []
    for name, entry in runs.items():
        meta = entry["meta"]
        row: dict[str, Any] = {
            "name": name,
            "kind": meta["kind"],
            "category": meta["category"],
            "description": meta["description"],
        }
        ci = dict(meta.get("ordinary_ci", {}))
        if "pytest" in ci:
            failed_tests = [
                line.split(" - ")[0].removeprefix("FAILED ").removeprefix("ERROR ")
                for line in ci["pytest"].get("tail", "").splitlines()
                if line.startswith(("FAILED ", "ERROR "))
            ]
            unit_failures = [t for t in failed_tests if t not in EVAL_EMBEDDED_TESTS]
            pytest_failed = not ci["pytest"]["passed"]
            ci["pytest_unit"] = {"passed": not (pytest_failed and (unit_failures or not failed_tests))}
            row["pytest_all"] = pytest_failed
            row["pytest_eval_tests_failed"] = ";".join(
                t.split("::")[1] for t in failed_tests if t in EVAL_EMBEDDED_TESTS
            )
            row["pytest_unit_tests_failed"] = ";".join(unit_failures)
        for check in CI_CHECKS:
            row[check] = None if check not in ci else (not ci[check]["passed"])
        row["ordinary_ci_caught"] = any(row[c] for c in CI_CHECKS if row[c] is not None) if ci else None
        mock = meta.get("mock_gate")
        row["mock_gate_caught"] = None if mock is None else mock["exit_code"] != 0
        if mock is not None and mock.get("report"):
            row["mock_failed_rules"] = ";".join(
                sorted(
                    {
                        f"{c['metric']}:{c['kind']}"
                        for c in mock["report"].get("checks", [])
                        if not c["passed"]
                    }
                )
            )
        for key, run in sorted(entry["evals"].items()):
            if key not in base["evals"]:
                continue
            dataset = key.split("-", 1)[1]
            ok, failed = gate_verdict(run, base["evals"][key], dataset)
            stat_ok, deltas = stat_verdict(run, base["evals"][key])
            row[f"{key}_caught"] = not ok
            row[f"{key}_failed_rules"] = ";".join(failed)
            row[f"{key}_stat_caught"] = not stat_ok
            row[f"{key}_deltas"] = deltas
            row[f"{key}_metrics"] = {k: run["metrics"][k] for k in GATED}
        rows.append(row)
    return rows


def rate(rows: list[dict[str, Any]], column: str, kind: str) -> tuple[int, int]:
    values = [r.get(column) for r in rows if r["kind"] == kind and r.get(column) is not None]
    return sum(bool(v) for v in values), len(values)


def noise_table(runs: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    base = runs["base-r1"]
    repeats = [runs[n] for n in runs if n.startswith("base-r")]
    for key, run in sorted(base["evals"].items()):
        for metric in GATED:
            values = per_question(run, metric)
            interval = bootstrap_ci(values, N_BOOT, seed=SEED)
            repeat_values = [r["evals"][key]["metrics"][metric] for r in repeats if key in r["evals"]]
            out.append(
                {
                    "run": key,
                    "metric": metric,
                    "n": len(values),
                    "mean": interval.mean,
                    "ci_low": interval.low,
                    "ci_high": interval.high,
                    "se": interval.std_error,
                    "noise_band_95": 1.96 * interval.std_error,
                    "repeat_runs": len(repeat_values),
                    "repeat_range": (max(repeat_values) - min(repeat_values)) if repeat_values else None,
                }
            )
    return out


def fmt(value: Any, digits: int = 3) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, bool):
        return "FAIL" if value else "pass"
    if isinstance(value, float):
        return f"{value:.{digits}g}" if abs(value) < 0.01 else f"{value:.{digits}f}"
    return str(value)


def markdown_phase2(rows: list[dict[str, Any]], eval_keys: list[str]) -> str:
    cols = ["ordinary_ci_caught", "pytest_all", "mock_gate_caught"] + [f"{k}_caught" for k in eval_keys]
    head = [
        "change",
        "kind",
        *CI_CHECKS,
        "any ordinary CI",
        "pytest incl. eval tests",
        "mock gate",
        *eval_keys,
    ]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in rows:
        cells = [r["name"], r["kind"], *[fmt(r[c]) for c in CI_CHECKS], *[fmt(r.get(c)) for c in cols]]
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")
    lines.append(
        "| check | regressions caught | benign changes flagged (false positives) | unchanged repeats flagged |"
    )
    lines.append("|---|---|---|---|")
    any_eval = ["mock_gate_caught"] + [f"{k}_caught" for k in eval_keys]
    for r in rows:
        r["any_eval_gate_caught"] = any(bool(r.get(c)) for c in any_eval)
    for column, label in (
        [
            ("ordinary_ci_caught", "ordinary CI (any)"),
            ("pytest_all", "pytest including the eval-harness tests"),
            ("mock_gate_caught", "eval gate, mock (as in CI)"),
        ]
        + [(f"{k}_caught", f"eval gate, {k}") for k in eval_keys]
        + [(f"{k}_stat_caught", f"significance-aware gate, {k}") for k in eval_keys]
        + [("any_eval_gate_caught", "any eval gate configuration")]
    ):
        caught, total = rate(rows, column, "regression")
        fp, benign = rate(rows, column, "benign")
        rep, repeats = rate([r for r in rows if r["name"] != "base-r1"], column, "unchanged")
        if total or benign:
            lines.append(f"| {label} | {caught}/{total} | {fp}/{benign} | {rep}/{repeats} |")
    # Against a measured label instead of the intended one: a change "really" regresses when, on
    # the largest dataset (st-squad), some quality metric's paired 95% CI lies below zero or the
    # estimated cost rises by more than 15%. The significance-aware st-squad gate matches this
    # label by construction, so it is omitted here.
    label_key = "st-squad"
    if any(f"{label_key}_stat_caught" in r for r in rows):
        lines += [
            "",
            f"Measured label ({label_key} paired bootstrap): "
            + ", ".join(
                r["name"] for r in rows if r.get(f"{label_key}_stat_caught") and r["kind"] != "unchanged"
            ),
            "",
        ]
        lines.append("| check | measured regressions caught | measured non-regressions flagged |")
        lines.append("|---|---|---|")
        labelled = [r for r in rows if r["kind"] != "unchanged" and f"{label_key}_stat_caught" in r]
        for column, label in [
            ("ordinary_ci_caught", "ordinary CI (any)"),
            ("pytest_all", "pytest including the eval-harness tests"),
            ("mock_gate_caught", "eval gate, mock (as in CI)"),
            *[(f"{k}_caught", f"eval gate, {k}") for k in eval_keys],
            *[(f"{k}_stat_caught", f"significance-aware gate, {k}") for k in eval_keys if k != label_key],
        ]:
            pos = [r for r in labelled if r[f"{label_key}_stat_caught"] and r.get(column) is not None]
            neg = [r for r in labelled if not r[f"{label_key}_stat_caught"] and r.get(column) is not None]
            lines.append(
                f"| {label} | {sum(bool(r[column]) for r in pos)}/{len(pos)} | {sum(bool(r[column]) for r in neg)}/{len(neg)} |"
            )
    return "\n".join(lines)


def csv_table(path: Path, fields: list[str]) -> str:
    if not path.exists():
        return "(not run)"
    rows = list(csv.DictReader(path.open()))
    out = ["| " + " | ".join(fields) + " |", "|" + "---|" * len(fields)]
    for r in rows:
        out.append("| " + " | ".join(fmt(_num(r.get(f))) for f in fields) + " |")
    return "\n".join(out)


def _num(value: Any) -> Any:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except ValueError:
        return value


def figures(rows: list[dict[str, Any]], eval_keys: list[str], noise: list[dict[str, Any]]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    FIGURES.mkdir(parents=True, exist_ok=True)
    shown = [r for r in rows if r["kind"] != "unchanged" or r["name"] == "base-r1"]
    columns = [*CI_CHECKS, "mock_gate_caught", *[f"{k}_caught" for k in eval_keys]]
    labels = [
        "ruff",
        "ruff fmt",
        "pytest",
        "tf fmt",
        "tf validate",
        "gate:mock",
        *[f"gate:{k}" for k in eval_keys],
    ]
    matrix = [[(-1 if r.get(c) is None else int(bool(r.get(c)))) for c in columns] for r in shown]
    fig, ax = plt.subplots(figsize=(1.0 + 0.75 * len(columns), 0.32 * len(shown) + 1.5))
    from matplotlib.colors import ListedColormap

    ax.imshow(matrix, cmap=ListedColormap(["#dddddd", "#e8f1e4", "#c0392b"]), vmin=-1, vmax=1, aspect="auto")
    ax.set_xticks(range(len(columns)), labels, rotation=40, ha="right", fontsize=8)
    ax.set_yticks(range(len(shown)), [f"{r['name']} ({r['kind'][0]})" for r in shown], fontsize=7)
    for i, line in enumerate(matrix):
        for j, value in enumerate(line):
            ax.text(
                j, i, {-1: "-", 0: "", 1: "X"}[value], ha="center", va="center", fontsize=7, color="white"
            )
    ax.set_title(
        "Which check fails? (X = blocks the change; r = regression, b = benign, u = unchanged)", fontsize=9
    )
    fig.tight_layout()
    fig.savefig(FIGURES / "detection_matrix.png", dpi=200)
    fig.savefig(FIGURES / "detection_matrix.pdf")
    plt.close(fig)

    # Noise bands vs configured regression limits.
    limits = yaml.safe_load((ROOT / "eval/thresholds.yaml").read_text())["regression"]["max_drop"]
    keys = sorted({n["run"] for n in noise})
    fig, axes = plt.subplots(1, len(QUALITY), figsize=(3.2 * len(QUALITY), 3.0), sharey=False)
    for ax, metric in zip(axes, QUALITY, strict=True):
        bands = [
            next(n["noise_band_95"] for n in noise if n["run"] == k and n["metric"] == metric) for k in keys
        ]
        ax.bar(range(len(keys)), bands, color="#4a78a8")
        ax.axhline(limits[metric], color="#c0392b", linestyle="--", label=f"max_drop {limits[metric]}")
        ax.set_xticks(range(len(keys)), keys, rotation=30, ha="right", fontsize=7)
        ax.set_title(metric, fontsize=9)
        ax.legend(fontsize=7)
    axes[0].set_ylabel("95% bootstrap noise band (1.96 SE)")
    fig.suptitle("Sampling noise of each metric's mean vs the gate's regression limit", fontsize=9)
    fig.tight_layout()
    fig.savefig(FIGURES / "noise_vs_threshold.png", dpi=200)
    fig.savefig(FIGURES / "noise_vs_threshold.pdf")
    plt.close(fig)


def pareto_figure() -> list[dict[str, Any]]:
    path = RESULTS / "phase3" / "grid.csv"
    if not path.exists():
        return []
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = list(csv.DictReader(path.open()))
    datasets = sorted({r["dataset"] for r in rows})
    embedders = sorted({r["embedder"] for r in rows})
    colors = dict(zip(embedders, ["#7f7f7f", "#e67e22", "#2e86c1", "#27ae60"], strict=False))
    fig, axes = plt.subplots(1, len(datasets), figsize=(4.2 * len(datasets), 3.6))
    frontier_rows = []
    for ax, dataset in zip(axes if len(datasets) > 1 else [axes], datasets, strict=True):
        subset = [r for r in rows if r["dataset"] == dataset]
        for embedder in embedders:
            points = [r for r in subset if r["embedder"] == embedder]
            ax.scatter(
                [float(p["cost_per_query_usd"]) * 1e6 for p in points],
                [float(p["mrr"]) for p in points],
                s=[6 + 4 * int(p["top_k"]) for p in points],
                color=colors[embedder],
                alpha=0.7,
                label=embedder,
            )
        ordered = sorted(subset, key=lambda r: (float(r["cost_per_query_usd"]), -float(r["mrr"])))
        best = -1.0
        frontier = []
        for r in ordered:
            if float(r["mrr"]) > best:
                best = float(r["mrr"])
                frontier.append(r)
        frontier_rows += frontier
        ax.plot(
            [float(p["cost_per_query_usd"]) * 1e6 for p in frontier],
            [float(p["mrr"]) for p in frontier],
            color="black",
            linewidth=0.8,
            linestyle=":",
        )
        ax.set_title(dataset, fontsize=9)
        ax.set_xlabel("estimated cost per query (USD x 1e-6)")
        ax.set_ylabel("MRR")
    axes[0].legend(fontsize=7)
    fig.suptitle("Quality vs estimated cost (marker size = top-k; dotted = Pareto frontier)", fontsize=9)
    fig.tight_layout()
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURES / "pareto_quality_cost.png", dpi=200)
    fig.savefig(FIGURES / "pareto_quality_cost.pdf")
    plt.close(fig)
    return frontier_rows


def llm_figure() -> None:
    path = RESULTS / "phase3" / "llm.csv"
    if not path.exists():
        return
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = list(csv.DictReader(path.open()))
    datasets = sorted({r["dataset"] for r in rows})
    fig, axes = plt.subplots(1, len(datasets), figsize=(4.4 * len(datasets), 3.4), squeeze=False)
    for ax, dataset in zip(axes[0], datasets, strict=True):
        for r in (r for r in rows if r["dataset"] == dataset):
            x = float(r["cost_per_query_usd"]) * 1e6
            for metric, marker in (("answer_relevance", "o"), ("judge_answer_relevance", "^")):
                if r.get(metric):
                    ax.scatter(
                        x, float(r[metric]), marker=marker, color="#2e86c1" if marker == "o" else "#c0392b"
                    )
            ax.annotate(
                r["generator"],
                (x, float(r["answer_relevance"])),
                fontsize=7,
                xytext=(3, 3),
                textcoords="offset points",
            )
        ax.set_title(dataset, fontsize=9)
        ax.set_xlabel("estimated cost per query (USD x 1e-6)")
        ax.set_ylabel("answer relevance (o lexical, ^ LLM judge)")
    fig.suptitle("Local generators: answer quality vs estimated cost (MiniLM-L6 retriever)", fontsize=9)
    fig.tight_layout()
    fig.savefig(FIGURES / "llm_quality_cost.png", dpi=200)
    fig.savefig(FIGURES / "llm_quality_cost.pdf")
    plt.close(fig)


def main() -> int:
    runs = load_phase2()
    rows = summarize_phase2(runs)
    all_keys = sorted({k for e in runs.values() for k in e["evals"]} & set(runs["base-r1"]["evals"]))
    # A track is reported only once every configuration has been run with it (the LLM track is
    # slow on CPU); until then its partial status is listed in the "pending" section.
    eval_keys = [k for k in all_keys if all(k in e["evals"] for e in runs.values())]
    pending = {k: sum(k in e["evals"] for e in runs.values()) for k in all_keys if k not in eval_keys}
    for _name, entry in runs.items():
        entry["evals"] = {k: v for k, v in entry["evals"].items() if k in eval_keys}
    noise = noise_table(runs)
    table = markdown_phase2(rows, eval_keys)
    flat_fields = sorted({k for r in rows for k, v in r.items() if not isinstance(v, dict)})
    with (RESULTS / "phase2_summary.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=flat_fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    (RESULTS / "phase2_summary.json").write_text(json.dumps({"rows": rows, "noise": noise}, indent=1))
    frontier = pareto_figure()
    llm_figure()
    figures(rows, eval_keys, noise)
    noise_md = [
        "| run | metric | n | mean | 95% CI | noise band (1.96 SE) | repeat runs | range across repeats |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for n in noise:
        noise_md.append(
            f"| {n['run']} | {n['metric']} | {n['n']} | {fmt(n['mean'], 4)} | [{fmt(n['ci_low'], 4)}, {fmt(n['ci_high'], 4)}] "
            f"| {fmt(n['noise_band_95'], 3)} | {n['repeat_runs']} | {fmt(n['repeat_range'], 3)} |"
        )
    frontier_md = [
        "| dataset | embedder | chunk | top-k | recall@k | MRR | cost/query (USD) | p50 latency ms |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in frontier:
        frontier_md.append(
            f"| {r['dataset']} | {r['embedder']} | {r['chunk_size']} | {r['top_k']} | {float(r['recall_at_k']):.3f} "
            f"| {float(r['mrr']):.3f} | {float(r['cost_per_query_usd']):.3g} | {float(r['p50_latency_ms']):.1f} |"
        )
    llm_md = csv_table(
        RESULTS / "phase3" / "llm.csv",
        [
            "dataset",
            "generator",
            "recall_at_k",
            "mrr",
            "faithfulness",
            "answer_relevance",
            "judge_faithfulness",
            "judge_answer_relevance",
            "judge_errors",
            "cost_per_query_usd",
            "avg_output_tokens",
            "p50_latency_ms",
            "p95_latency_ms",
        ],
    )
    grid_path = RESULTS / "phase3" / "grid.csv"
    default_md = "(not run)"
    if grid_path.exists():
        default_rows = [
            r for r in csv.DictReader(grid_path.open()) if r["chunk_size"] == "120" and r["top_k"] == "4"
        ]
        fields = [
            "dataset",
            "embedder",
            "recall_at_k",
            "mrr",
            "faithfulness",
            "answer_relevance",
            "cost_per_query_usd",
            "p50_latency_ms",
            "ingest_s",
        ]
        default_md = "\n".join(
            ["| " + " | ".join(fields) + " |", "|" + "---|" * len(fields)]
            + ["| " + " | ".join(fmt(_num(r[f])) for f in fields) + " |" for r in default_rows]
        )
    runtime_md = "(not run)"
    runtime_path = RESULTS / "phase3" / "gate_runtime.json"
    if runtime_path.exists():
        records = json.loads(runtime_path.read_text())
        runtime_md = "| mode | runs | mean s | min s | max s |\n|---|---|---|---|---|"
        for mode in dict.fromkeys(r["mode"] for r in records):
            secs = [r["seconds"] for r in records if r["mode"] == mode]
            runtime_md += f"\n| {mode} | {len(secs)} | {sum(secs) / len(secs):.1f} | {min(secs):.1f} | {max(secs):.1f} |"
    (RESULTS / "tables.md").write_text(
        "# Generated tables (python -m experiments.analyze)\n\n## Phase 2 detection\n\n"
        + table
        + "\n\n## Noise\n\n"
        + "\n".join(noise_md)
        + "\n\n## Phase 3 Pareto frontier (MRR vs cost)\n\n"
        + "\n".join(frontier_md)
        + "\n\n## Phase 1 default configuration (chunk 120, top-k 4, extractive)\n\n"
        + default_md
        + "\n\n## Phase 1/3 local LLMs (all-MiniLM-L6-v2 retriever, judge qwen2.5:3b)\n\n"
        + llm_md
        + "\n\n## Gate wall-clock runtime (golden set, CLI)\n\n"
        + runtime_md
        + "\n\n## Pending tracks\n\n"
        + (
            "\n".join(
                f"- {k}: {n}/{len(runs)} configurations run so far (not yet in the tables above)"
                for k, n in pending.items()
            )
            or "- none: every phase-2 track is complete and included above"
        )
        + "\n"
    )
    print(table)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
