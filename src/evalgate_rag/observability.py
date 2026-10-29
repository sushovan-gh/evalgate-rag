"""CloudWatch Embedded Metric Format (EMF) helpers: structured logs become metrics for free."""

from __future__ import annotations

import json
import time
from collections.abc import Mapping

NAMESPACE = "EvalGateRAG"


def emf_record(
    metrics: Mapping[str, tuple[float, str]],
    dimensions: Mapping[str, str],
    namespace: str = NAMESPACE,
    properties: Mapping[str, object] | None = None,
) -> dict[str, object]:
    return {
        "_aws": {
            "Timestamp": int(time.time() * 1000),
            "CloudWatchMetrics": [
                {
                    "Namespace": namespace,
                    "Dimensions": [list(dimensions.keys())],
                    "Metrics": [{"Name": name, "Unit": unit} for name, (_, unit) in metrics.items()],
                }
            ],
        },
        **dict(dimensions),
        **{name: value for name, (value, _) in metrics.items()},
        **dict(properties or {}),
    }


def emit_metrics(
    metrics: Mapping[str, tuple[float, str]],
    dimensions: Mapping[str, str],
    namespace: str = NAMESPACE,
    properties: Mapping[str, object] | None = None,
) -> None:
    print(json.dumps(emf_record(metrics, dimensions, namespace, properties)))
