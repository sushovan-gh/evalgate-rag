"""Per-query cost estimation from token usage and a pricing table (``config/pricing.yaml``)."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class Usage:
    embedding_tokens: int = 0
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass(frozen=True)
class CostBreakdown:
    embedding_usd: float
    generation_input_usd: float
    generation_output_usd: float
    infrastructure_usd: float

    @property
    def total_usd(self) -> float:
        return (
            self.embedding_usd
            + self.generation_input_usd
            + self.generation_output_usd
            + self.infrastructure_usd
        )

    def to_dict(self) -> dict[str, float]:
        return {**asdict(self), "total_usd": self.total_usd}


class Pricing:
    def __init__(self, data: Mapping[str, Any]) -> None:
        self.models: dict[str, dict[str, float]] = {
            k: {kk: float(vv) for kk, vv in v.items()} for k, v in (data.get("models") or {}).items()
        }
        self.infrastructure: dict[str, float] = {
            k: float(v) for k, v in (data.get("infrastructure_per_query_usd") or {}).items()
        }

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> Pricing:
        environ = os.environ if environ is None else environ
        return cls(json.loads(environ.get("PRICING_CONFIG") or "{}"))

    def _rate(self, model_id: str, field: str) -> float:
        # Cross-region inference profiles ("us.amazon.nova-lite-v1:0") price like the base model.
        model = self.models.get(model_id)
        if model is None and "." in model_id:
            model = self.models.get(model_id.split(".", 1)[1])
        if model is None:
            raise KeyError(f"No pricing entry for model {model_id!r} in config/pricing.yaml")
        return model.get(field, 0.0)

    def estimate(self, usage: Usage, *, embedding_model: str, generation_model: str) -> CostBreakdown:
        return CostBreakdown(
            embedding_usd=usage.embedding_tokens / 1000 * self._rate(embedding_model, "input_per_1k"),
            generation_input_usd=usage.input_tokens / 1000 * self._rate(generation_model, "input_per_1k"),
            generation_output_usd=usage.output_tokens / 1000 * self._rate(generation_model, "output_per_1k"),
            infrastructure_usd=sum(self.infrastructure.values()),
        )
