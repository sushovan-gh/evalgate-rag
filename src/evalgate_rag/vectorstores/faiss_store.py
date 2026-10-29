"""FAISS vector store for local mode: exact search, optional on-disk persistence.

The store implements the same ``upsert`` / ``query`` / ``delete`` contract as the AWS backends.
String keys (``<source>#<n>``) are mapped to stable 64-bit ids so that upserts replace vectors
in place and deletes remove them, exactly like S3 Vectors.

Persistence layout (``index_dir``)::

    index.faiss   the FAISS index (IndexIDMap2 over a flat inner-product or L2 index)
    store.json    dimension, metric, key -> id map, metadata and free-form ``extra`` state

Cosine similarity is computed as inner product over L2-normalised vectors, so scores are in
[-1, 1] like the other backends. With ``metric="euclidean"`` the score is ``1 / (1 + distance)``.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from .base import Hit, Record

INDEX_FILE = "index.faiss"
STATE_FILE = "store.json"
METRICS = ("cosine", "euclidean")


def _require_faiss() -> tuple[Any, Any]:
    try:
        import faiss
        import numpy as np
    except ImportError as error:  # pragma: no cover - exercised only without the extra
        raise ImportError(
            "The FAISS vector store needs the optional dependencies: pip install 'evalgate-rag[local]'"
        ) from error
    return faiss, np


class FaissVectorStore:
    def __init__(self, dimension: int, metric: str = "cosine", index_dir: str | Path | None = None) -> None:
        if dimension <= 0:
            raise ValueError("dimension must be positive")
        if metric not in METRICS:
            raise ValueError(f"metric must be one of {METRICS}")
        self._faiss, self._np = _require_faiss()
        self.dimension = dimension
        self.metric = metric
        self.index_dir = Path(index_dir) if index_dir else None
        self._key_to_id: dict[str, int] = {}
        self._id_to_key: dict[int, str] = {}
        self._metadata: dict[int, dict[str, Any]] = {}
        self._next_id = 1
        self.extra: dict[str, Any] = {}
        self._index = self._new_index()

    # -- construction / persistence -------------------------------------------------------
    def _new_index(self) -> Any:
        flat = (
            self._faiss.IndexFlatIP(self.dimension)
            if self.metric == "cosine"
            else self._faiss.IndexFlatL2(self.dimension)
        )
        return self._faiss.IndexIDMap2(flat)

    @classmethod
    def open(cls, index_dir: str | Path, dimension: int, metric: str = "cosine") -> FaissVectorStore:
        """Load a persisted store, or create an empty one if ``index_dir`` holds none.

        Raises ``ValueError`` if the persisted index was built with another dimension or metric,
        which happens when the embedding provider changes; delete the directory and re-ingest.
        """
        store = cls(dimension, metric, index_dir)
        state_path = Path(index_dir) / STATE_FILE
        index_path = Path(index_dir) / INDEX_FILE
        if not state_path.exists() or not index_path.exists():
            return store
        state = json.loads(state_path.read_text(encoding="utf-8"))
        if state["dimension"] != dimension or state["metric"] != metric:
            raise ValueError(
                f"Index in {index_dir} has dimension={state['dimension']} metric={state['metric']}, "
                f"expected dimension={dimension} metric={metric}. Remove it and ingest again."
            )
        store._index = store._faiss.read_index(str(index_path))
        store._key_to_id = {k: int(v) for k, v in state["keys"].items()}
        store._id_to_key = {v: k for k, v in store._key_to_id.items()}
        store._metadata = {int(k): v for k, v in state["metadata"].items()}
        store._next_id = int(state["next_id"])
        store.extra = dict(state.get("extra") or {})
        return store

    def save(self) -> None:
        if self.index_dir is None:
            return
        self.index_dir.mkdir(parents=True, exist_ok=True)
        state = {
            "dimension": self.dimension,
            "metric": self.metric,
            "next_id": self._next_id,
            "keys": self._key_to_id,
            "metadata": {str(k): v for k, v in self._metadata.items()},
            "extra": self.extra,
        }
        # Write to temporary files first so a crash never leaves a half-written index behind.
        index_tmp = self.index_dir / f"{INDEX_FILE}.tmp"
        self._faiss.write_index(self._index, str(index_tmp))
        fd, state_tmp = tempfile.mkstemp(dir=self.index_dir, suffix=".json.tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(state, handle)
        os.replace(index_tmp, self.index_dir / INDEX_FILE)
        os.replace(state_tmp, self.index_dir / STATE_FILE)

    # -- VectorStore contract -------------------------------------------------------------
    def __len__(self) -> int:
        return int(self._index.ntotal)

    def keys(self) -> list[str]:
        return sorted(self._key_to_id)

    def _matrix(self, vectors: Sequence[Sequence[float]]) -> Any:
        matrix = self._np.asarray(vectors, dtype="float32").reshape(len(vectors), -1)
        if matrix.shape[1] != self.dimension:
            raise ValueError(f"Expected vectors of dimension {self.dimension}, got {matrix.shape[1]}")
        if self.metric == "cosine":
            matrix = self._np.ascontiguousarray(matrix)
            self._faiss.normalize_L2(matrix)
        return matrix

    def upsert(self, records: Sequence[Record]) -> None:
        if not records:
            return
        latest = {r.key: r for r in records}  # last write wins within a batch
        self.delete([k for k in latest if k in self._key_to_id])
        ids = []
        for key, record in latest.items():
            ids.append(self._next_id)
            self._key_to_id[key] = self._next_id
            self._id_to_key[self._next_id] = key
            self._metadata[self._next_id] = dict(record.metadata)
            self._next_id += 1
        matrix = self._matrix([r.vector for r in latest.values()])
        self._index.add_with_ids(matrix, self._np.asarray(ids, dtype="int64"))

    def query(self, vector: Sequence[float], top_k: int) -> list[Hit]:
        if top_k <= 0 or len(self) == 0:
            return []
        scores, ids = self._index.search(self._matrix([vector]), min(top_k, len(self)))
        hits: list[Hit] = []
        for score, vid in zip(scores[0], ids[0], strict=True):
            if vid < 0:
                continue
            key = self._id_to_key[int(vid)]
            metadata = dict(self._metadata[int(vid)])
            value = float(score) if self.metric == "cosine" else 1.0 / (1.0 + float(score))
            hits.append(Hit(key, value, metadata))
        hits.sort(key=lambda h: (-h.score, h.key))  # deterministic order on ties
        return hits

    def delete(self, keys: Sequence[str]) -> None:
        ids = [self._key_to_id.pop(k) for k in keys if k in self._key_to_id]
        if not ids:
            return
        for vid in ids:
            self._metadata.pop(vid, None)
            self._id_to_key.pop(vid, None)
        self._index.remove_ids(self._np.asarray(ids, dtype="int64"))
