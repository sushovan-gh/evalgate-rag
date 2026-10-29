"""Quality and cost gate: absolute thresholds plus regression limits against a baseline."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class Check:
    metric: str
    kind: str  # "absolute" | "regression"
    value: float
    limit: float
    comparator: str  # ">=" | "<="
    passed: bool
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def evaluate_gate(
    metrics: Mapping[str, float],
    thresholds: Mapping[str, Any],
    baseline: Mapping[str, float] | None = None,
) -> list[Check]:
    checks: list[Check] = []

    for metric, rule in (thresholds.get("absolute") or {}).items():
        if metric not in metrics:
            raise KeyError(f"Threshold references unknown metric {metric!r}")
        value = float(metrics[metric])
        if "min" in rule:
            limit = float(rule["min"])
            checks.append(Check(metric, "absolute", value, limit, ">=", value >= limit))
        if "max" in rule:
            limit = float(rule["max"])
            checks.append(Check(metric, "absolute", value, limit, "<=", value <= limit))

    regression = thresholds.get("regression") or {}
    if baseline:
        for metric, max_drop in (regression.get("max_drop") or {}).items():
            if metric in baseline and metric in metrics:
                limit = float(baseline[metric]) - float(max_drop)
                value = float(metrics[metric])
                checks.append(
                    Check(
                        metric,
                        "regression",
                        value,
                        limit,
                        ">=",
                        value >= limit - 1e-12,
                        f"baseline {baseline[metric]:.4g}, max drop {max_drop}",
                    )
                )
        for metric, pct in (regression.get("max_increase_pct") or {}).items():
            if metric in baseline and metric in metrics:
                limit = float(baseline[metric]) * (1 + float(pct) / 100)
                value = float(metrics[metric])
                checks.append(
                    Check(
                        metric,
                        "regression",
                        value,
                        limit,
                        "<=",
                        value <= limit + 1e-12,
                        f"baseline {baseline[metric]:.4g}, max increase {pct}%",
                    )
                )
    return checks
