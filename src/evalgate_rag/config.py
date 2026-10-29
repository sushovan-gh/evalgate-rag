"""Pipeline configuration.

``config/pipeline.yaml`` is the single source of truth. Terraform serialises it into the
``PIPELINE_CONFIG`` environment variable of each Lambda function, and the eval harness loads the
same file, so a pull request that changes chunking, retrieval depth or the model is evaluated
with exactly the values that would be deployed.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from typing import Any

DEFAULT_SYSTEM_PROMPT = (
    "You are a precise assistant. Answer the question using only the numbered context passages. "
    "Cite passages like [1]. If the context does not contain the answer, say you do not know."
)


@dataclass(frozen=True)
class ChunkingConfig:
    chunk_size: int = 120
    chunk_overlap: int = 30
    include_title: bool = True

    def __post_init__(self) -> None:
        if self.chunk_size <= 0:
            raise ValueError("chunking.chunk_size must be positive")
        if not 0 <= self.chunk_overlap < self.chunk_size:
            raise ValueError("chunking.chunk_overlap must be >= 0 and < chunk_size")


@dataclass(frozen=True)
class EmbeddingConfig:
    model_id: str = "amazon.titan-embed-text-v2:0"
    dimensions: int = 512


@dataclass(frozen=True)
class RetrievalConfig:
    top_k: int = 4
    distance_metric: str = "cosine"
    min_score: float = 0.0

    def __post_init__(self) -> None:
        if not 1 <= self.top_k <= 50:
            raise ValueError("retrieval.top_k must be between 1 and 50")


@dataclass(frozen=True)
class GenerationConfig:
    model_id: str = "amazon.nova-lite-v1:0"
    max_output_tokens: int = 400
    temperature: float = 0.0
    system_prompt: str = DEFAULT_SYSTEM_PROMPT


@dataclass(frozen=True)
class PipelineConfig:
    chunking: ChunkingConfig = field(default_factory=ChunkingConfig)
    embedding: EmbeddingConfig = field(default_factory=EmbeddingConfig)
    retrieval: RetrievalConfig = field(default_factory=RetrievalConfig)
    generation: GenerationConfig = field(default_factory=GenerationConfig)

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any] | None) -> PipelineConfig:
        data = dict(data or {})
        return cls(
            chunking=ChunkingConfig(**(data.get("chunking") or {})),
            embedding=EmbeddingConfig(**(data.get("embedding") or {})),
            retrieval=RetrievalConfig(**(data.get("retrieval") or {})),
            generation=GenerationConfig(**(data.get("generation") or {})),
        )

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> PipelineConfig:
        environ = os.environ if environ is None else environ
        raw = environ.get("PIPELINE_CONFIG")
        return cls.from_mapping(json.loads(raw) if raw else None)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def fingerprint(self) -> str:
        """Short, stable hash used to tie eval reports and API responses to a config."""
        canonical = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()[:12]


def deep_merge(base: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    """Recursively merge ``override`` into ``base`` without mutating either."""
    merged: dict[str, Any] = dict(base)
    for key, value in override.items():
        if isinstance(value, Mapping) and isinstance(merged.get(key), Mapping):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged
