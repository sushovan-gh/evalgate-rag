"""Golden dataset and corpus loading."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class GoldenExample:
    id: str
    question: str
    relevant_sources: list[str]
    reference_answer: str
    tags: list[str] = field(default_factory=list)


def load_golden(path: Path) -> list[GoldenExample]:
    examples: list[GoldenExample] = []
    seen: set[str] = set()
    for line_no, line in enumerate(path.read_text().splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("//"):
            continue
        row = json.loads(line)
        missing = {"id", "question", "relevant_sources", "reference_answer"} - row.keys()
        if missing:
            raise ValueError(f"{path}:{line_no}: missing fields {sorted(missing)}")
        if row["id"] in seen:
            raise ValueError(f"{path}:{line_no}: duplicate id {row['id']!r}")
        seen.add(row["id"])
        examples.append(
            GoldenExample(
                id=row["id"],
                question=row["question"],
                relevant_sources=list(row["relevant_sources"]),
                reference_answer=row["reference_answer"],
                tags=list(row.get("tags", [])),
            )
        )
    if not examples:
        raise ValueError(f"{path}: golden dataset is empty")
    return examples


def load_corpus(directory: Path) -> dict[str, str]:
    """Return {source_name: text} for every Markdown/text file, keyed by path relative to root."""
    docs = {
        str(p.relative_to(directory)): p.read_text()
        for p in sorted(directory.rglob("*"))
        if p.is_file() and p.suffix in {".md", ".markdown", ".txt"}
    }
    if not docs:
        raise ValueError(f"{directory}: corpus is empty")
    return docs
