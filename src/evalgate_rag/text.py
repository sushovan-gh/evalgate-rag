"""Small, dependency-free text utilities shared by chunking, offline embeddings and metrics."""

from __future__ import annotations

import math
import re

_WORD_RE = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])")

STOPWORDS = frozenset(
    """
    a an and are as at be been being but by can could did do does doing for from had has have
    having he her here hers him his how i if in into is it its itself just me more most my no nor
    not of off on once only or other our ours out over own same she should so some such than that
    the their theirs them then there these they this those through to too under until up very was
    we were what when where which while who whom why will with would you your yours about above
    after again against all am any because before below between both during each few further
    s t don shall may might must also via per use used using
    """.split()
)


def tokenize(text: str) -> list[str]:
    """Lower-case word tokens (alphanumeric, keeps simple contractions)."""
    return _WORD_RE.findall(text.lower())


def stem(token: str) -> str:
    """A deliberately tiny suffix stripper; good enough to align 'deploys' with 'deploy'."""
    stemmed = _strip_suffix(token)
    if len(stemmed) > 3 and stemmed.endswith("e"):
        stemmed = stemmed[:-1]  # 'rotate' and 'rotated' both become 'rotat'
    return stemmed


def _strip_suffix(token: str) -> str:
    if len(token) <= 4:
        return token
    if token.endswith(("ies", "ied")):
        return token[:-3] + "y"
    if token.endswith(("sses", "shes", "ches", "xes", "zes")):
        return token[:-2]
    for suffix in ("ingly", "edly", "ing", "ed"):
        if len(token) > len(suffix) + 2 and token.endswith(suffix):
            return token[: -len(suffix)]
    if token.endswith("s") and not token.endswith(("ss", "us", "is")):
        return token[:-1]
    return token


def content_terms(text: str) -> list[str]:
    """Stemmed tokens with stopwords and single characters removed."""
    return [stem(t) for t in tokenize(text) if t not in STOPWORDS and len(t) > 1]


def split_sentences(text: str) -> list[str]:
    """Split prose into sentences. Markdown headings and list items are treated as sentences."""
    sentences: list[str] = []
    for line in text.splitlines():
        line = line.strip().lstrip("#").strip().lstrip("-*").strip()
        if not line:
            continue
        sentences.extend(s.strip() for s in _SENTENCE_RE.split(line) if s.strip())
    return sentences


def estimate_tokens(text: str) -> int:
    """Approximate token count (~4 characters per token for English text)."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))
