"""Word-window chunking with overlap and an optional document-title header per chunk."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from .config import ChunkingConfig


@dataclass(frozen=True)
class Chunk:
    key: str
    source: str
    index: int
    text: str


def document_title(text: str, fallback: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            return stripped.lstrip("#").strip() or fallback
        if stripped:
            break
    return fallback


def source_prefix(source: str) -> str:
    """Stable, storage-safe key prefix for every chunk of a source document."""
    return hashlib.sha1(source.encode(), usedforsecurity=False).hexdigest()[:16]


def chunk_document(source: str, text: str, config: ChunkingConfig) -> list[Chunk]:
    """Split ``text`` into overlapping windows of ``chunk_size`` words.

    Markdown section headings are kept as plain words so they contribute to retrieval, while
    the document title is prepended to every chunk (a "contextual chunk header"), which helps
    short chunks stay attributable to their document.
    """
    title = document_title(text, fallback=source.rsplit("/", 1)[-1])
    words: list[str] = []
    title_skipped = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            if not title_skipped:
                title_skipped = True  # the document title is carried by the chunk header
                continue
            stripped = stripped.lstrip("#").strip()  # keep section headings as plain words
        words.extend(stripped.split())

    if not words:
        return []

    step = config.chunk_size - config.chunk_overlap
    prefix = source_prefix(source)
    chunks: list[Chunk] = []
    start = 0
    while start < len(words):
        window = words[start : start + config.chunk_size]
        body = " ".join(window)
        chunk_text = f"{title}\n{body}" if config.include_title else body
        chunks.append(Chunk(f"{prefix}#{len(chunks):04d}", source, len(chunks), chunk_text))
        if start + config.chunk_size >= len(words):
            break
        start += step
    return chunks
