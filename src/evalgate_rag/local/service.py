"""Local RAG service: pipeline construction plus an incrementally synced, persistent index."""

from __future__ import annotations

import hashlib
import json
import os
import threading
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..config import LocalConfig, PipelineConfig
from ..embeddings import Embedder
from ..generation import Generator
from ..pipeline import Answer, RagPipeline
from ..pricing import Pricing
from ..vectorstores import InMemoryVectorStore, VectorStore
from .providers import build_embedder, build_generator, embedder_identity

DEFAULT_CONFIG = "config/pipeline.yaml"
DEFAULT_PRICING = "config/pricing.yaml"
DEFAULT_CORPUS = "eval/corpus"


@dataclass
class SyncReport:
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    unchanged: int = 0
    rebuilt: bool = False
    chunks: int = 0

    def to_dict(self) -> dict[str, Any]:
        return dict(vars(self))


def load_settings(
    config_path: str | os.PathLike[str] | None = None,
    pricing_path: str | os.PathLike[str] | None = None,
    profiles: Sequence[str | os.PathLike[str]] = (),
    environ: Mapping[str, str] | None = None,
) -> tuple[PipelineConfig, Pricing]:
    """Load the pipeline config (plus profiles) and pricing table, honouring ``EVALGATE_*`` paths."""
    import yaml

    environ = os.environ if environ is None else environ
    config_path = config_path or environ.get("EVALGATE_CONFIG", DEFAULT_CONFIG)
    pricing_path = pricing_path or environ.get("EVALGATE_PRICING", DEFAULT_PRICING)
    env_profiles = [p for p in environ.get("EVALGATE_PROFILES", "").split(",") if p.strip()]
    config = PipelineConfig.load(config_path, [*env_profiles, *profiles])
    with open(pricing_path, encoding="utf-8") as handle:
        pricing = Pricing(yaml.safe_load(handle) or {})
    return config, pricing


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class LocalRag:
    """The deployable :class:`RagPipeline` wired to local providers.

    With ``persist=True`` and the FAISS store, vectors live in ``local.index_dir`` and
    :meth:`sync` only re-embeds documents whose content changed. The index is rebuilt from scratch
    when the embedder, chunking settings or distance metric change, because old vectors would no
    longer be comparable.
    """

    def __init__(
        self,
        config: PipelineConfig,
        pricing: Pricing | None = None,
        *,
        persist: bool = True,
        environ: Mapping[str, str] | None = None,
        embedder: Embedder | None = None,
        generator: Generator | None = None,
    ) -> None:
        self.local: LocalConfig = config.local.with_env(environ)
        self.config = config
        embedder = embedder or build_embedder(config, self.local)
        generator = generator or build_generator(self.local, environ)
        self.signature = _sha(
            json.dumps(
                {
                    "embedder": embedder_identity(config, self.local),
                    "chunking": vars(config.chunking),
                    "metric": config.retrieval.distance_metric,
                },
                sort_keys=True,
            )
        )[:16]
        self.persist = persist and self.local.vector_store == "faiss"
        self._sources: dict[str, dict[str, Any]] = {}
        self._rebuilt = False
        store = self._open_store(embedder.dimensions)
        self.pipeline = RagPipeline(config, embedder, store, generator, pricing)
        self._lock = threading.Lock()

    # -- store --------------------------------------------------------------------------------
    def _open_store(self, dimension: int) -> VectorStore:
        if self.local.vector_store == "memory":
            return InMemoryVectorStore()
        from ..vectorstores.faiss_store import FaissVectorStore

        metric = self.config.retrieval.distance_metric
        if not self.persist:
            return FaissVectorStore(dimension, metric)
        index_dir = Path(self.local.index_dir)
        try:
            store = FaissVectorStore.open(index_dir, dimension, metric)
        except ValueError:
            store = None
        if store is None or store.extra.get("signature") != self.signature:
            self._rebuilt = store is None or len(store) > 0
            store = FaissVectorStore(dimension, metric, index_dir)
        self._sources = dict(store.extra.get("sources") or {})
        return store

    def _save(self) -> None:
        store = self.pipeline.store
        if self.persist and hasattr(store, "save"):
            store.extra = {"signature": self.signature, "sources": self._sources}
            store.save()

    # -- operations ---------------------------------------------------------------------------
    @property
    def documents(self) -> list[str]:
        return sorted(self._sources)

    @property
    def chunk_count(self) -> int:
        return len(self.pipeline.store)  # type: ignore[arg-type]

    def sync(self, corpus: Mapping[str, str], prune: bool = True) -> SyncReport:
        """Make the index reflect ``corpus`` ({source: text}); unchanged documents are skipped."""
        report = SyncReport(rebuilt=self._rebuilt)
        self._rebuilt = False
        with self._lock:
            if prune:
                for source in sorted(set(self._sources) - set(corpus)):
                    self.pipeline.store.delete(self._sources.pop(source)["keys"])
                    report.removed.append(source)
            for source, text in corpus.items():
                digest = _sha(text)
                previous = self._sources.get(source)
                if previous and previous["sha256"] == digest:
                    report.unchanged += 1
                    continue
                if previous:
                    self.pipeline.store.delete(previous["keys"])
                keys = self.pipeline.ingest(source, text)
                self._sources[source] = {"sha256": digest, "keys": keys}
                (report.updated if previous else report.added).append(source)
            self._save()
            report.chunks = self.chunk_count
        return report

    def answer(self, question: str, top_k: int | None = None) -> Answer:
        with self._lock:
            return self.pipeline.answer(question, top_k)

    def describe(self) -> dict[str, Any]:
        return {
            "vector_store": self.local.vector_store,
            "index_dir": self.local.index_dir if self.persist else None,
            "embedding_provider": self.local.embedding_provider,
            "generation_provider": self.local.generation_provider,
            "generation_model": (
                None if self.local.generation_provider == "extractive" else self.local.generation_model
            ),
            "priced_as": {
                "embedding": self.config.embedding.model_id,
                "generation": self.config.generation.model_id,
            },
            "documents": len(self._sources),
            "chunks": self.chunk_count,
            "config_fingerprint": self.config.fingerprint(),
        }
