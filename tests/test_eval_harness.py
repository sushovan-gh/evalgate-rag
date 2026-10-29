import json
from pathlib import Path

import pytest
import yaml

from evalgate import metrics as m
from evalgate.cli import main
from evalgate.dataset import load_corpus, load_golden
from evalgate.gate import evaluate_gate
from evalgate_rag.config import PipelineConfig


def test_retrieval_metrics():
    assert m.recall_at_k(["a", "b", "c"], ["c"], 2) == 0.0
    assert m.recall_at_k(["a", "b", "c"], ["c", "a"], 3) == 1.0
    assert m.reciprocal_rank(["x", "y", "a"], ["a"]) == pytest.approx(1 / 3)
    assert m.reciprocal_rank(["x"], ["a"]) == 0.0


def test_answer_metrics():
    ctx = ["Encryption keys are rotated every 90 days."]
    assert m.faithfulness("Keys are rotated every 90 days [1].", ctx) == 1.0
    assert m.faithfulness("Bananas grow on tall purple trees.", ctx) == 0.0
    assert m.faithfulness("I do not know based on the provided context.", ctx) == 1.0
    assert m.answer_relevance("Keys rotate every 90 days.", "Rotated every 90 days.") == 1.0
    assert m.answer_relevance("Something else.", "Rotated every 90 days.") == 0.0
    assert m.percentile([1, 2, 3, 4, 100], 95) == 100


def test_gate_absolute_and_regression():
    thresholds = {
        "absolute": {"recall_at_k": {"min": 0.8}, "cost_per_query_usd": {"max": 0.001}},
        "regression": {"max_drop": {"recall_at_k": 0.05}, "max_increase_pct": {"cost_per_query_usd": 10}},
    }
    baseline = {"recall_at_k": 0.95, "cost_per_query_usd": 0.0005}
    ok = evaluate_gate({"recall_at_k": 0.92, "cost_per_query_usd": 0.00054}, thresholds, baseline)
    assert all(c.passed for c in ok) and len(ok) == 4
    bad = evaluate_gate({"recall_at_k": 0.85, "cost_per_query_usd": 0.0006}, thresholds, baseline)
    failed = {(c.metric, c.kind) for c in bad if not c.passed}
    assert failed == {("recall_at_k", "regression"), ("cost_per_query_usd", "regression")}
    with pytest.raises(KeyError):
        evaluate_gate({}, thresholds)


def test_repo_eval_assets_are_consistent(repo_root: Path):
    corpus = load_corpus(repo_root / "eval/corpus")
    golden = load_golden(repo_root / "eval/golden.jsonl")
    assert len(golden) >= 20
    for example in golden:
        assert set(example.relevant_sources) <= corpus.keys(), example.id
    config = PipelineConfig.from_mapping(yaml.safe_load((repo_root / "config/pipeline.yaml").read_text()))
    pricing = yaml.safe_load((repo_root / "config/pricing.yaml").read_text())["models"]
    assert config.embedding.model_id in pricing and config.generation.model_id in pricing
    for profile in (repo_root / "eval/profiles").glob("*.yaml"):
        assert isinstance(yaml.safe_load(profile.read_text()), dict)


def test_golden_loader_rejects_bad_rows(tmp_path: Path):
    path = tmp_path / "g.jsonl"
    path.write_text('{"id": "a", "question": "q"}\n')
    with pytest.raises(ValueError, match="missing fields"):
        load_golden(path)
    row = {"id": "a", "question": "q", "relevant_sources": [], "reference_answer": "r"}
    path.write_text(json.dumps(row) + "\n" + json.dumps(row) + "\n")
    with pytest.raises(ValueError, match="duplicate"):
        load_golden(path)


def run_cli(repo_root: Path, tmp_path: Path, *extra: str) -> int:
    return main(
        [
            "run",
            "--config",
            str(repo_root / "config/pipeline.yaml"),
            "--pricing",
            str(repo_root / "config/pricing.yaml"),
            "--dataset",
            str(repo_root / "eval/golden.jsonl"),
            "--corpus",
            str(repo_root / "eval/corpus"),
            "--thresholds",
            str(repo_root / "eval/thresholds.yaml"),
            "--out",
            str(tmp_path / "out"),
            *extra,
        ]
    )


def test_cli_mock_run_passes_and_writes_reports(repo_root, tmp_path, monkeypatch):
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert run_cli(repo_root, tmp_path, "--baseline", str(repo_root / "eval/baseline.json")) == 0
    report = json.loads((tmp_path / "out/report.json").read_text())
    assert report["passed"] is True and report["mode"] == "mock"
    assert "Eval gate passed" in summary.read_text()
    assert (tmp_path / "out/report.md").read_text().startswith("<!-- evalgate-report -->")


def test_committed_baseline_matches_current_mock_run(repo_root, tmp_path):
    baseline = json.loads((repo_root / "eval/baseline.json").read_text())
    assert run_cli(repo_root, tmp_path, "--baseline", str(tmp_path / "none.json")) == 0
    metrics = json.loads((tmp_path / "out/report.json").read_text())["metrics"]
    for key, value in baseline.items():
        assert metrics[key] == pytest.approx(value, rel=1e-6), key


@pytest.mark.parametrize("profile", ["degraded-retrieval.yaml", "expensive-model.yaml"])
def test_cli_degraded_profiles_fail_the_gate(repo_root, tmp_path, profile):
    code = run_cli(
        repo_root,
        tmp_path,
        "--baseline",
        str(repo_root / "eval/baseline.json"),
        "--profile",
        str(repo_root / "eval/profiles" / profile),
    )
    assert code == 1
    assert "Eval gate failed" in (tmp_path / "out/report.md").read_text()


def test_cli_refuses_baseline_update_on_failure(repo_root, tmp_path):
    baseline = tmp_path / "baseline.json"
    code = run_cli(
        repo_root,
        tmp_path,
        "--baseline",
        str(baseline),
        "--update-baseline",
        "--profile",
        str(repo_root / "eval/profiles/degraded-retrieval.yaml"),
    )
    assert code == 1 and not baseline.exists()


def test_cli_judge_requires_live_mode(repo_root, tmp_path):
    assert run_cli(repo_root, tmp_path, "--judge") == 2
