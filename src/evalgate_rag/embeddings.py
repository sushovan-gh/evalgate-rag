"""Embedding providers.

* ``BedrockEmbedder`` calls an Amazon Bedrock embedding model (Titan Text Embeddings V2 by default).
* ``HashingEmbedder`` is a deterministic, offline feature-hashing embedder used by the eval
  harness in mock mode and by unit tests. It needs no network access or credentials.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from .text import content_terms, estimate_tokens


@dataclass
class EmbeddingResult:
    vectors: list[list[float]]
    input_tokens: int


class Embedder(Protocol):
    dimensions: int

    def embed(self, texts: Sequence[str]) -> EmbeddingResult: ...


def _normalise(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vector))
    return [v / norm for v in vector] if norm else vector


class HashingEmbedder:
    """Signed feature hashing over stemmed unigrams and bigrams, log-scaled and L2-normalised."""

    def __init__(self, dimensions: int = 512) -> None:
        if dimensions <= 0:
            raise ValueError("dimensions must be positive")
        self.dimensions = dimensions

    def _features(self, text: str) -> Counter[str]:
        terms = content_terms(text)
        features: Counter[str] = Counter(terms)
        features.update(f"{a}_{b}" for a, b in itertools.pairwise(terms))
        return features

    def embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        for feature, count in self._features(text).items():
            digest = hashlib.blake2b(feature.encode(), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "little") % self.dimensions
            sign = 1.0 if digest[4] & 1 else -1.0
            vector[index] += sign * (1.0 + math.log(count))
        return _normalise(vector)

    def embed(self, texts: Sequence[str]) -> EmbeddingResult:
        return EmbeddingResult(
            vectors=[self.embed_one(t) for t in texts],
            input_tokens=sum(estimate_tokens(t) for t in texts),
        )


class BedrockEmbedder:
    """Amazon Titan Text Embeddings V2 via ``bedrock-runtime:InvokeModel``."""

    def __init__(self, model_id: str, dimensions: int, client: Any | None = None) -> None:
        self.model_id = model_id
        self.dimensions = dimensions
        if client is None:
            import boto3

            client = boto3.client("bedrock-runtime")
        self._client = client

    def embed(self, texts: Sequence[str]) -> EmbeddingResult:
        vectors: list[list[float]] = []
        tokens = 0
        for text in texts:
            body = {"inputText": text, "dimensions": self.dimensions, "normalize": True}
            response = self._client.invoke_model(
                modelId=self.model_id,
                body=json.dumps(body),
                contentType="application/json",
                accept="application/json",
            )
            payload = json.loads(response["body"].read())
            vectors.append([float(v) for v in payload["embedding"]])
            tokens += int(payload.get("inputTextTokenCount", estimate_tokens(text)))
        return EmbeddingResult(vectors=vectors, input_tokens=tokens)
