from __future__ import annotations

import math
from collections.abc import Sequence

from .base import Hit, Record


class InMemoryVectorStore:
    """Exact cosine-similarity search held in process memory (eval harness, tests, local dev)."""

    def __init__(self) -> None:
        self._records: dict[str, Record] = {}

    def __len__(self) -> int:
        return len(self._records)

    def upsert(self, records: Sequence[Record]) -> None:
        for record in records:
            self._records[record.key] = record

    def query(self, vector: Sequence[float], top_k: int) -> list[Hit]:
        q_norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        scored: list[Hit] = []
        for record in self._records.values():
            r_norm = math.sqrt(sum(v * v for v in record.vector)) or 1.0
            score = sum(a * b for a, b in zip(vector, record.vector, strict=False)) / (q_norm * r_norm)
            scored.append(Hit(record.key, score, dict(record.metadata)))
        scored.sort(key=lambda h: (-h.score, h.key))
        return scored[:top_k]

    def delete(self, keys: Sequence[str]) -> None:
        for key in keys:
            self._records.pop(key, None)
