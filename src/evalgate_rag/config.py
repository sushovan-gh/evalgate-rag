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
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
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


EMBEDDING_PROVIDERS = ("hashing", "sentence-transformers")
GENERATION_PROVIDERS = ("extractive", "openai-compatible", "ollama")
LOCAL_VECTOR_STORES = ("faiss", "memory")

# Environment variables that override the ``local`` section, e.g. in Docker or Codespaces.
LOCAL_ENV_OVERRIDES = {
    "vector_store": "EVALGATE_VECTOR_STORE",
    "index_dir": "EVALGATE_INDEX_DIR",
    "embedding_provider": "EVALGATE_EMBEDDING_PROVIDER",
    "embedding_model": "EVALGATE_EMBEDDING_MODEL",
    "generation_provider": "EVALGATE_GENERATION_PROVIDER",
    "generation_model": "EVALGATE_LLM_MODEL",
    "generation_base_url": "EVALGATE_LLM_BASE_URL",
}


@dataclass(frozen=True)
class LocalConfig:
    """Providers for local mode (laptop, Docker, Codespaces). Ignored by the AWS deployment.

    API keys are never part of the configuration: an OpenAI-compatible endpoint that needs one
    reads it from the ``EVALGATE_LLM_API_KEY`` environment variable at request time.
    """

    vector_store: str = "faiss"
    index_dir: str = ".local/index"
    embedding_provider: str = "hashing"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    generation_provider: str = "extractive"
    generation_model: str = "llama3.2"
    generation_base_url: str = "http://localhost:11434/v1"
    generation_timeout_s: float = 120.0

    def __post_init__(self) -> None:
        if self.vector_store not in LOCAL_VECTOR_STORES:
            raise ValueError(f"local.vector_store must be one of {LOCAL_VECTOR_STORES}")
        if self.embedding_provider not in EMBEDDING_PROVIDERS:
            raise ValueError(f"local.embedding_provider must be one of {EMBEDDING_PROVIDERS}")
        if self.generation_provider not in GENERATION_PROVIDERS:
            raise ValueError(f"local.generation_provider must be one of {GENERATION_PROVIDERS}")

    def with_env(self, environ: Mapping[str, str] | None = None) -> LocalConfig:
        environ = os.environ if environ is None else environ
        overrides = {name: environ[var] for name, var in LOCAL_ENV_OVERRIDES.items() if environ.get(var)}
        return replace(self, **overrides) if overrides else self


@dataclass(frozen=True)
class PipelineConfig:
    chunking: ChunkingConfig = field(default_factory=ChunkingConfig)
    embedding: EmbeddingConfig = field(default_factory=EmbeddingConfig)
    retrieval: RetrievalConfig = field(default_factory=RetrievalConfig)
    generation: GenerationConfig = field(default_factory=GenerationConfig)
    local: LocalConfig = field(default_factory=LocalConfig)

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any] | None) -> PipelineConfig:
        data = dict(data or {})
        return cls(
            chunking=ChunkingConfig(**(data.get("chunking") or {})),
            embedding=EmbeddingConfig(**(data.get("embedding") or {})),
            retrieval=RetrievalConfig(**(data.get("retrieval") or {})),
            generation=GenerationConfig(**(data.get("generation") or {})),
            local=LocalConfig(**(data.get("local") or {})),
        )

    @classmethod
    def load(
        cls, path: str | os.PathLike[str], profiles: Sequence[str | os.PathLike[str]] = ()
    ) -> PipelineConfig:
        """Load ``config/pipeline.yaml`` plus optional profile overrides (later files win)."""
        import yaml

        with open(path, encoding="utf-8") as handle:
            data: dict[str, Any] = yaml.safe_load(handle) or {}
        for profile in profiles:
            with open(profile, encoding="utf-8") as handle:
                data = deep_merge(data, yaml.safe_load(handle) or {})
        return cls.from_mapping(data)

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> PipelineConfig:
        environ = os.environ if environ is None else environ
        raw = environ.get("PIPELINE_CONFIG")
        return cls.from_mapping(json.loads(raw) if raw else None)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def fingerprint(self) -> str:
        """Short, stable hash used to tie eval reports and API responses to a config.

        Only the deployable sections are hashed; the ``local`` provider choice does not change
        the fingerprint of the pipeline that would run on AWS.
        """
        deployable = {k: v for k, v in self.to_dict().items() if k != "local"}
        canonical = json.dumps(deployable, sort_keys=True, separators=(",", ":"))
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
