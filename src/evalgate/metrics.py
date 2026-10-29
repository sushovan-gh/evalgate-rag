"""Retrieval and answer-quality metrics.

Retrieval metrics operate on ranked *source documents* (chunks are de-duplicated by source).
Answer metrics are lexical and deterministic so they can run offline in CI; an optional
LLM-as-judge (see ``judge.py``) can replace them in live mode.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from evalgate_rag.text import content_terms, split_sentences

SUPPORT_THRESHOLD = 0.6
REFUSAL_RE = re.compile(r"\b(i do not know|i don't know|not (?:contained|mentioned) in the context)\b", re.I)


def recall_at_k(retrieved: Sequence[str], relevant: Sequence[str], k: int) -> float:
    if not relevant:
        return 1.0
    top = set(retrieved[:k])
    return len(top & set(relevant)) / len(set(relevant))


def reciprocal_rank(retrieved: Sequence[str], relevant: Sequence[str]) -> float:
    relevant_set = set(relevant)
    for rank, source in enumerate(retrieved, start=1):
        if source in relevant_set:
            return 1.0 / rank
    return 0.0


def _strip_citations(text: str) -> str:
    return re.sub(r"\[\d+\]", "", text)


def faithfulness(answer: str, contexts: Sequence[str]) -> float:
    """Share of answer sentences whose content terms are mostly present in the retrieved context.

    A refusal ("I do not know") is treated as faithful: it makes no unsupported claim.
    """
    if REFUSAL_RE.search(answer):
        return 1.0
    sentences = [s for s in split_sentences(_strip_citations(answer)) if content_terms(s)]
    if not sentences:
        return 1.0
    context_terms = set(content_terms(" ".join(contexts)))
    supported = 0
    for sentence in sentences:
        terms = set(content_terms(sentence))
        if len(terms & context_terms) / len(terms) >= SUPPORT_THRESHOLD:
            supported += 1
    return supported / len(sentences)


def answer_relevance(answer: str, reference: str) -> float:
    """Coverage of the reference answer's key terms by the generated answer (0..1)."""
    reference_terms = set(content_terms(reference))
    if not reference_terms:
        return 1.0
    answer_terms = set(content_terms(_strip_citations(answer)))
    return len(reference_terms & answer_terms) / len(reference_terms)


def mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def percentile(values: Sequence[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(pct / 100 * (len(ordered) - 1))))
    return ordered[index]
