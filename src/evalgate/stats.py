"""Resampling statistics for eval results: bootstrap confidence intervals and paired deltas.

Eval sets are small (tens to hundreds of questions), so a fixed regression threshold such as
"recall may not drop by more than 0.03" should be compared with the sampling noise of the metric
on that set. These helpers are dependency-free and deterministic for a given seed.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class Interval:
    mean: float
    low: float
    high: float
    std_error: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _quantile(ordered: Sequence[float], q: float) -> float:
    """Linear-interpolation quantile of an already sorted sequence."""
    if not ordered:
        raise ValueError("quantile of an empty sequence")
    position = (len(ordered) - 1) * q
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return float(ordered[lower])
    return float(ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower))


def bootstrap_means(values: Sequence[float], n_boot: int = 2000, seed: int = 0) -> list[float]:
    """Means of n_boot resamples (with replacement) of values."""
    if not values:
        raise ValueError("bootstrap of an empty sequence")
    rng = random.Random(seed)  # noqa: S311 - statistical resampling, not cryptography
    n = len(values)
    data = list(values)
    return [sum(data[rng.randrange(n)] for _ in range(n)) / n for _ in range(n_boot)]


def bootstrap_ci(values: Sequence[float], n_boot: int = 2000, alpha: float = 0.05, seed: int = 0) -> Interval:
    """Percentile bootstrap confidence interval for the mean of values."""
    means = sorted(bootstrap_means(values, n_boot, seed))
    centre = sum(values) / len(values)
    spread = sum((m - centre) ** 2 for m in means) / max(1, len(means) - 1)
    return Interval(
        mean=centre,
        low=_quantile(means, alpha / 2),
        high=_quantile(means, 1 - alpha / 2),
        std_error=math.sqrt(spread),
    )


def paired_delta_ci(
    candidate: Sequence[float],
    baseline: Sequence[float],
    n_boot: int = 2000,
    alpha: float = 0.05,
    seed: int = 0,
) -> Interval:
    """Bootstrap CI of mean(candidate - baseline) over the same questions (paired resampling)."""
    if len(candidate) != len(baseline):
        raise ValueError("paired samples must have the same length")
    return bootstrap_ci([c - b for c, b in zip(candidate, baseline, strict=True)], n_boot, alpha, seed)


def significant_drop(interval: Interval, min_effect: float = 0.0) -> bool:
    """True when the whole CI of a paired delta lies below -min_effect (a real regression)."""
    return interval.high < -min_effect


def noise_band(values: Sequence[float], z: float = 1.96, n_boot: int = 2000, seed: int = 0) -> float:
    """Half-width (z standard errors) of the sampling noise of a metric's mean on this set.

    A regression threshold smaller than this band cannot be distinguished from resampling noise
    of the eval set itself; one much larger than it lets real regressions through.
    """
    return z * bootstrap_ci(values, n_boot=n_boot, seed=seed).std_error
