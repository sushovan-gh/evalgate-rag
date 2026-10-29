"""Embedding and generation providers for local mode.

None of these talk to AWS. The defaults (``hashing`` + ``extractive``) need no downloads and no
keys; ``sentence-transformers`` downloads a model on first use; ``ollama`` and
``openai-compatible`` call an HTTP endpoint you run or choose. API keys are read from the
``EVALGATE_LLM_API_KEY`` environment variable only and are never logged or persisted.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from typing import Any
from urllib.parse import urlparse

from ..config import LocalConfig, PipelineConfig
from ..embeddings import Embedder, EmbeddingResult, HashingEmbedder
from ..generation import ExtractiveGenerator, Generation, Generator
from ..text import estimate_tokens

API_KEY_ENV = "EVALGATE_LLM_API_KEY"  # name of the variable, never the key itself
OLLAMA_DEFAULT_BASE_URL = "http://localhost:11434/v1"


class SentenceTransformerEmbedder:
    """Local embeddings with a sentence-transformers model (CPU is fine for small corpora).

    Vectors are L2-normalised so cosine similarity is an inner product, matching the other stores.
    Token counts come from the model tokenizer so cost estimates stay comparable.
    """

    def __init__(self, model_name: str, model: Any | None = None) -> None:
        if model is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as error:  # pragma: no cover - depends on the optional extra
                raise ImportError(
                    "embedding_provider 'sentence-transformers' needs: pip install 'evalgate-rag[local-ml]'"
                ) from error
            model = SentenceTransformer(model_name, device=os.environ.get("EVALGATE_DEVICE") or None)
        self.model_name = model_name
        self._model = model
        get_dim = getattr(model, "get_embedding_dimension", None) or model.get_sentence_embedding_dimension
        self.dimensions = int(get_dim())

    def _count_tokens(self, texts: Sequence[str]) -> int:
        tokenizer = getattr(self._model, "tokenizer", None)
        if tokenizer is None:
            return sum(estimate_tokens(t) for t in texts)
        return sum(len(tokenizer.encode(t, add_special_tokens=False)) for t in texts)

    def embed(self, texts: Sequence[str]) -> EmbeddingResult:
        if not texts:
            return EmbeddingResult(vectors=[], input_tokens=0)
        matrix = self._model.encode(list(texts), normalize_embeddings=True, convert_to_numpy=True)
        return EmbeddingResult(
            vectors=[[float(v) for v in row] for row in matrix],
            input_tokens=self._count_tokens(texts),
        )


class OpenAICompatibleGenerator:
    """Chat completions against any OpenAI-compatible endpoint (Ollama, vLLM, llama.cpp, hosted).

    ``base_url`` is the API root that contains ``/chat/completions``, e.g.
    ``http://localhost:11434/v1`` for Ollama.
    """

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout_s: float = 120.0,
    ) -> None:
        if urlparse(base_url).scheme not in {"http", "https"}:
            raise ValueError("generation_base_url must be an http(s) URL")
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.model = model
        self._api_key = api_key
        self.timeout_s = timeout_s

    def __repr__(self) -> str:  # keep the key out of logs and tracebacks
        return f"OpenAICompatibleGenerator(url={self.url!r}, model={self.model!r})"

    def generate(
        self,
        *,
        question: str,
        contexts: Sequence[str],
        system: str,
        prompt: str,
        max_tokens: int,
        temperature: float,
    ) -> Generation:
        body = json.dumps(
            {
                "model": self.model,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                "max_tokens": max_tokens,
                "temperature": temperature,
                "stream": False,
            }
        ).encode()
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        request = urllib.request.Request(self.url, data=body, headers=headers, method="POST")  # noqa: S310
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_s) as response:  # noqa: S310 - http(s) only
                payload = json.loads(response.read())
        except urllib.error.HTTPError as error:
            raise RuntimeError(f"Generation endpoint returned HTTP {error.code} for {self.url}") from error
        except urllib.error.URLError as error:
            raise RuntimeError(f"Generation endpoint {self.url} is unreachable: {error.reason}") from error
        choices = payload.get("choices") or []
        if not choices:
            raise RuntimeError("Generation endpoint returned no choices")
        text = str((choices[0].get("message") or {}).get("content") or "").strip()
        usage = payload.get("usage") or {}
        return Generation(
            text=text,
            input_tokens=int(usage.get("prompt_tokens") or estimate_tokens(system) + estimate_tokens(prompt)),
            output_tokens=int(usage.get("completion_tokens") or estimate_tokens(text)),
        )


def build_embedder(config: PipelineConfig, local: LocalConfig) -> Embedder:
    if local.embedding_provider == "sentence-transformers":
        return SentenceTransformerEmbedder(local.embedding_model)
    return HashingEmbedder(config.embedding.dimensions)


def embedder_identity(config: PipelineConfig, local: LocalConfig) -> str:
    """Identifies which vectors an index holds; a change forces a rebuild of the local index."""
    if local.embedding_provider == "sentence-transformers":
        return f"sentence-transformers:{local.embedding_model}"
    return f"hashing:{config.embedding.dimensions}"


def build_generator(local: LocalConfig, environ: Mapping[str, str] | None = None) -> Generator:
    environ = os.environ if environ is None else environ
    if local.generation_provider == "extractive":
        return ExtractiveGenerator()
    base_url = local.generation_base_url
    if local.generation_provider == "ollama" and not base_url:
        base_url = OLLAMA_DEFAULT_BASE_URL
    return OpenAICompatibleGenerator(
        base_url=base_url,
        model=local.generation_model,
        api_key=environ.get(API_KEY_ENV) or None,
        timeout_s=local.generation_timeout_s,
    )
