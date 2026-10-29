from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class Record:
    key: str
    vector: list[float]
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Hit:
    key: str
    score: float
    metadata: dict[str, Any] = field(default_factory=dict)


class VectorStore(Protocol):
    def upsert(self, records: Sequence[Record]) -> None: ...

    def query(self, vector: Sequence[float], top_k: int) -> list[Hit]: ...

    def delete(self, keys: Sequence[str]) -> None: ...
