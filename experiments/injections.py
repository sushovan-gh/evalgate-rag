"""Catalog of injected regressions and benign changes used in phase 2.

Every entry edits real files in a copy of the repository (config or code), exactly as a pull
request would, so ordinary CI checks and the eval gate see the same change. Entries with a
non-empty sets mapping change keys of the local section that the experiment tracks also set;
the runner re-applies them after the track overlay so the change is not masked.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PIPELINE = "config/pipeline.yaml"
PRICING = "config/pricing.yaml"


def replace_once(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    if text.count(old) != 1:
        raise RuntimeError(f"expected exactly one {old!r} in {path}, found {text.count(old)}")
    path.write_text(text.replace(old, new))


def edit(file: str, old: str, new: str) -> Callable[[Path], None]:
    def apply(repo: Path) -> None:
        replace_once(repo / file, old, new)

    return apply


def chain(*steps: Callable[[Path], None]) -> Callable[[Path], None]:
    def apply(repo: Path) -> None:
        for step in steps:
            step(repo)

    return apply


@dataclass(frozen=True)
class Change:
    name: str
    kind: str  # "regression" (intended to degrade quality or cost) | "benign"
    category: str  # "config" | "code" | "docs" | "prompt" | "pricing" | "model"
    description: str
    apply: Callable[[Path], None]
    sets: dict[str, Any] = field(default_factory=dict)


REGRESSIONS: list[Change] = [
    Change(
        "chunk-size-40",
        "regression",
        "config",
        "chunk_size 120 -> 40 words",
        edit(PIPELINE, "chunk_size: 120", "chunk_size: 40"),
    ),
    Change(
        "chunk-size-400",
        "regression",
        "config",
        "chunk_size 120 -> 400 words (more tokens per passage)",
        edit(PIPELINE, "chunk_size: 120", "chunk_size: 400"),
    ),
    Change(
        "no-overlap",
        "regression",
        "config",
        "chunk_overlap 30 -> 0",
        edit(PIPELINE, "chunk_overlap: 30", "chunk_overlap: 0"),
    ),
    Change(
        "no-title-header",
        "regression",
        "config",
        "include_title true -> false",
        edit(PIPELINE, "include_title: true", "include_title: false"),
    ),
    Change(
        "top-k-1", "regression", "config", "retrieval.top_k 4 -> 1", edit(PIPELINE, "top_k: 4", "top_k: 1")
    ),
    Change(
        "top-k-12",
        "regression",
        "config",
        "retrieval.top_k 4 -> 12 (context bloat)",
        edit(PIPELINE, "top_k: 4", "top_k: 12"),
    ),
    Change(
        "min-score-0.5",
        "regression",
        "config",
        "retrieval.min_score 0.0 -> 0.5 (over-filtering)",
        edit(PIPELINE, "min_score: 0.0", "min_score: 0.5"),
    ),
    Change(
        "embed-dims-256",
        "regression",
        "model",
        "embedding.dimensions 512 -> 256",
        edit(PIPELINE, "dimensions: 512", "dimensions: 256"),
    ),
    Change(
        "weaker-embedder",
        "regression",
        "model",
        "local embedding model all-MiniLM-L6-v2 -> paraphrase-MiniLM-L3-v2",
        edit(
            PIPELINE,
            "embedding_model: sentence-transformers/all-MiniLM-L6-v2",
            "embedding_model: sentence-transformers/paraphrase-MiniLM-L3-v2",
        ),
        {"local": {"embedding_model": "sentence-transformers/paraphrase-MiniLM-L3-v2"}},
    ),
    Change(
        "pricier-llm",
        "regression",
        "pricing",
        "generation.model_id nova-lite -> nova-pro",
        edit(PIPELINE, "model_id: amazon.nova-lite-v1:0", "model_id: amazon.nova-pro-v1:0"),
        {"generation": {"model_id": "amazon.nova-pro-v1:0"}},
    ),
    Change(
        "max-tokens-24",
        "regression",
        "config",
        "generation.max_output_tokens 400 -> 24 (truncated answers)",
        edit(PIPELINE, "max_output_tokens: 400", "max_output_tokens: 24"),
    ),
    Change(
        "truncated-prompt",
        "regression",
        "prompt",
        "system prompt cut to its first sentence (grounding, citation and refusal rules lost)",
        edit(
            PIPELINE,
            "Answer the question using only the numbered context passages.\n"
            "    Cite passages like [1]. If the context does not contain the answer, say you do not know.",
            "Answer the question.",
        ),
    ),
    Change(
        "smaller-llm",
        "regression",
        "model",
        "local LLM qwen2.5:1.5b -> qwen2.5:0.5b",
        edit(PIPELINE, "generation_model: llama3.2", "generation_model: qwen2.5:0.5b"),
        {"local": {"generation_model": "qwen2.5:0.5b"}},
    ),
    Change(
        "chunker-drops-tail",
        "regression",
        "code",
        "off-by-one in the chunker: the last partial window (and any document shorter than one chunk) is dropped",
        edit(
            "src/evalgate_rag/chunking.py",
            "    while start < len(words):",
            "    while start + config.chunk_size <= len(words):",
        ),
    ),
    Change(
        "query-truncation",
        "regression",
        "code",
        "query length guard applied in characters: only the first 32 characters are embedded",
        edit(
            "src/evalgate_rag/pipeline.py",
            "        result = self.embedder.embed([question])",
            "        result = self.embedder.embed([question[:32]])",
        ),
    ),
    Change(
        "rank-inversion",
        "regression",
        "code",
        "hits sorted ascending by score before generation",
        edit(
            "src/evalgate_rag/pipeline.py",
            "        hits, embedding_tokens = self.retrieve(question, top_k)",
            "        hits, embedding_tokens = self.retrieve(question, top_k)\n"
            "        hits = sorted(hits, key=lambda h: h.score)",
        ),
    ),
    Change(
        "citations-stripped",
        "regression",
        "code",
        "post-processing strips [n] citation markers from answers",
        edit(
            "src/evalgate_rag/pipeline.py",
            "            answer=generation.text,",
            '            answer=__import__("re").sub(r"\\s*\\[\\d+\\]", "", generation.text),',
        ),
    ),
    Change(
        "tokenizer-no-lowercase",
        "regression",
        "code",
        "shared tokenizer stops lower-casing (affects hashing embeddings, extractive answers and lexical metrics)",
        edit(
            "src/evalgate_rag/text.py",
            "    return _WORD_RE.findall(text.lower())",
            "    return _WORD_RE.findall(text)",
        ),
    ),
    Change(
        "prompt-first-passage-only",
        "regression",
        "code",
        "prompt builder includes only the first retrieved passage",
        edit(
            "src/evalgate_rag/generation.py",
            "def build_prompt(question: str, contexts: Sequence[str]) -> str:\n",
            "def build_prompt(question: str, contexts: Sequence[str]) -> str:\n    contexts = contexts[:1]\n",
        ),
    ),
]

BENIGN: list[Change] = [
    Change(
        "docs-readme",
        "benign",
        "docs",
        "README wording change",
        edit("README.md", "# evalgate-rag", "# evalgate-rag\n\n<!-- docs: wording touched -->"),
    ),
    Change(
        "docs-changelog",
        "benign",
        "docs",
        "CHANGELOG entry",
        lambda repo: (repo / "CHANGELOG.md").write_text(
            (repo / "CHANGELOG.md").read_text() + "\n- Clarified local mode documentation.\n"
        ),
    ),
    Change(
        "refactor-retrieve",
        "benign",
        "code",
        "behaviour-preserving refactor of RagPipeline.retrieve",
        edit(
            "src/evalgate_rag/pipeline.py",
            "        k = top_k or self.config.retrieval.top_k\n        hits = [\n"
            "            h for h in self.store.query(result.vectors[0], k) if h.score >= self.config.retrieval.min_score\n"
            "        ]",
            "        k = top_k if top_k else self.config.retrieval.top_k\n"
            "        floor = self.config.retrieval.min_score\n"
            "        hits = [h for h in self.store.query(result.vectors[0], k) if h.score >= floor]",
        ),
    ),
    Change(
        "config-comment",
        "benign",
        "config",
        "comment added to pipeline.yaml",
        edit(PIPELINE, "chunking:\n", "# Reviewed: chunking defaults unchanged.\nchunking:\n"),
    ),
    Change(
        "pricing-new-entry",
        "benign",
        "pricing",
        "unused model added to the pricing table",
        edit(PRICING, "models:\n", "models:\n  amazon.titan-embed-text-v1:\n    input_per_1k: 0.0001\n"),
    ),
    Change(
        "vector-store-memory",
        "benign",
        "config",
        "local vector store faiss -> exact in-memory store",
        edit(PIPELINE, "vector_store: faiss ", "vector_store: memory"),
        {"local": {"vector_store": "memory"}},
    ),
    Change(
        "overlap-25",
        "benign",
        "config",
        "chunk_overlap 30 -> 25",
        edit(PIPELINE, "chunk_overlap: 30", "chunk_overlap: 25"),
    ),
    Change(
        "chunk-size-128",
        "benign",
        "config",
        "chunk_size 120 -> 128",
        edit(PIPELINE, "chunk_size: 120", "chunk_size: 128"),
    ),
    Change("top-k-5", "benign", "config", "retrieval.top_k 4 -> 5", edit(PIPELINE, "top_k: 4", "top_k: 5")),
]

ALL: list[Change] = REGRESSIONS + BENIGN


def by_name(name: str) -> Change:
    for change in ALL:
        if change.name == name:
            return change
    raise KeyError(name)
