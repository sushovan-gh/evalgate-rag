"""Phase 2: does the eval gate catch regressions that ordinary CI misses?

For the unchanged repository, every regression in experiments/injections.py and every benign
change, this script:

1. copies the repository (without .git) and applies the change to real files;
2. runs the ordinary CI checks on the copy: ruff check, ruff format --check, pytest,
   terraform fmt -check and terraform validate in every root and module;
3. runs the eval gate exactly as CI does (evalgate run --mode mock, committed thresholds and
   baseline), recording its exit code;
4. runs experiments.evalrun on the copy for the requested tracks and datasets.

Gate verdicts for the real-model tracks are computed later by experiments.analyze, against a
baseline measured on the unchanged repository with the same track.

    python -m experiments.phase2 --tracks st:golden,st:squad --repeats 3
    python -m experiments.phase2 --tracks llm:golden --skip-ci --repeats 3
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from experiments.injections import ALL, Change

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "experiments" / "results" / "phase2"
WORK = Path(os.environ.get("EVALGATE_EXP_WORK", ROOT.parent / "evalgate-exp-work"))
TERRAFORM = os.environ.get("TERRAFORM", "terraform")
EXCLUDE = {
    ".git",
    ".venv",
    ".local",
    "reports",
    "paper",
    "results",
    "figures",
    ".pytest_cache",
    ".ruff_cache",
}
TF_DIRS = [
    "infra/bootstrap",
    "infra/envs/dev",
    "infra/envs/prod",
    *sorted(str(p.relative_to(ROOT)) for p in (ROOT / "infra/modules").iterdir() if p.is_dir()),
]


def make_copy(dest: Path, change: Change | None) -> None:
    if dest.exists():
        shutil.rmtree(dest)

    def ignore(directory: str, names: list[str]) -> set[str]:
        return {n for n in names if n in EXCLUDE or n == "__pycache__" or n.endswith(".egg-info")}

    shutil.copytree(ROOT, dest, symlinks=True, ignore=ignore)
    if change is not None:
        change.apply(dest)


def env_for(copy: Path) -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{copy / 'src'}{os.pathsep}{copy}"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def run(cmd: list[str], cwd: Path, env: dict[str, str], timeout: int = 3600) -> tuple[int, float, str]:
    started = time.perf_counter()
    proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout, check=False)
    return proc.returncode, time.perf_counter() - started, (proc.stdout + proc.stderr)[-4000:]


def ordinary_ci(copy: Path) -> dict[str, Any]:
    env = env_for(copy)
    py = sys.executable
    checks: dict[str, Any] = {}
    for name, cmd in {
        "ruff_check": [py, "-m", "ruff", "check", "."],
        "ruff_format": [py, "-m", "ruff", "format", "--check", "."],
        "pytest": [py, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
        "terraform_fmt": [TERRAFORM, "fmt", "-check", "-recursive", "infra"],
    }.items():
        code, seconds, tail = run(cmd, copy, env)
        checks[name] = {"passed": code == 0, "seconds": round(seconds, 2), "tail": "" if code == 0 else tail}
    failures, seconds = [], 0.0
    for directory in TF_DIRS:
        code, took, tail = run([TERRAFORM, f"-chdir={directory}", "validate", "-no-color"], copy, env)
        seconds += took
        if code != 0:
            failures.append({"dir": directory, "tail": tail})
    checks["terraform_validate"] = {
        "passed": not failures,
        "seconds": round(seconds, 2),
        "failures": failures,
    }
    return checks


def mock_gate(copy: Path) -> dict[str, Any]:
    out = copy / "reports" / "mock"
    code, seconds, tail = run(
        [sys.executable, "-m", "evalgate", "run", "--mode", "mock", "--out", str(out)], copy, env_for(copy)
    )
    report = json.loads((out / "report.json").read_text()) if (out / "report.json").exists() else {}
    report.pop("examples", None)  # per-question detail is in the track runs
    return {
        "exit_code": code,
        "seconds": round(seconds, 2),
        "report": report,
        "tail": "" if code == 0 else tail,
    }


def eval_track(copy: Path, change: Change | None, track: str, dataset: str, out: Path) -> dict[str, Any]:
    cmd = [
        sys.executable,
        "-m",
        "experiments.evalrun",
        "--repo",
        str(copy),
        "--dataset",
        dataset,
        "--track",
        track,
        "--out",
        str(out),
    ]
    if dataset != "golden":
        cmd.append("--no-answers")
    sets = change.sets if change is not None else {}
    for key, value in _flatten(sets).items():
        cmd += ["--set", f"{key}={value}"]
    code, seconds, tail = run(cmd, copy, env_for(copy))
    return {"exit_code": code, "seconds": round(seconds, 2), "tail": "" if code == 0 else tail}


def _flatten(mapping: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    flat: dict[str, Any] = {}
    for key, value in mapping.items():
        if isinstance(value, dict):
            flat.update(_flatten(value, f"{prefix}{key}."))
        else:
            flat[f"{prefix}{key}"] = value
    return flat


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Phase 2 injection experiment")
    parser.add_argument("--tracks", default="st:golden,st:squad", help="comma list of track:dataset")
    parser.add_argument("--only", default="", help="comma list of change names (default: all)")
    parser.add_argument("--repeats", type=int, default=3, help="runs of the unchanged repository")
    parser.add_argument("--skip-ci", action="store_true", help="skip ordinary CI checks and the mock gate")
    parser.add_argument("--work-suffix", default="")
    args = parser.parse_args(argv)
    tracks = [tuple(t.split(":")) for t in args.tracks.split(",") if t]
    wanted = {n for n in args.only.split(",") if n}
    changes: list[tuple[str, Change | None]] = [(f"base-r{i}", None) for i in range(1, args.repeats + 1)]
    changes += [(c.name, c) for c in ALL if not wanted or c.name in wanted]

    for name, change in changes:
        copy = WORK / f"copy{args.work_suffix}"
        make_copy(copy, change)
        target = RESULTS / name
        target.mkdir(parents=True, exist_ok=True)
        meta_path = target / "meta.json"
        meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
        meta.update(
            {
                "name": name,
                "kind": change.kind if change else "unchanged",
                "category": change.category if change else "none",
                "description": change.description if change else "unchanged repository",
            }
        )
        if not args.skip_ci:
            meta["ordinary_ci"] = ordinary_ci(copy)
            meta["mock_gate"] = mock_gate(copy)
        for track, dataset in tracks:
            status = eval_track(copy, change, track, dataset, target / f"{track}-{dataset}.json")
            meta.setdefault("eval_runs", {})[f"{track}-{dataset}"] = status
        meta_path.write_text(json.dumps(meta, indent=1))
        ci = meta.get("ordinary_ci", {})
        print(
            f"{name}: ci_fail={[k for k, v in ci.items() if not v['passed']]} "
            f"mock_exit={meta.get('mock_gate', {}).get('exit_code')} "
            f"evals={ {k: v['exit_code'] for k, v in meta.get('eval_runs', {}).items()} }",
            flush=True,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
