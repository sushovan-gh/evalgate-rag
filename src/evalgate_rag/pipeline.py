"""The RAG pipeline used by both the Lambda handlers and the evaluation harness."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from .chunking import chunk_document
from .config import PipelineConfig
from .embeddings import Embedder
from .generation import Generator, build_prompt
from .pricing import Pricing, Usage
from .vectorstores import Hit, Record, VectorStore


@dataclass
class Answer:
    question: str
    answer: str
    citations: list[dict[str, Any]]
    contexts: list[str]
    usage: Usage
    cost: dict[str, float] = field(default_factory=dict)
    latency_ms: float = 0.0

    @property
    def retrieved_sources(self) -> list[str]:
        """Distinct source documents in rank order."""
        seen: list[str] = []
        for citation in self.citations:
            if citation["source"] not in seen:
                seen.append(citation["source"])
        return seen

    def to_dict(self, include_context: bool = False) -> dict[str, Any]:
        body: dict[str, Any] = {
            "answer": self.answer,
            "citations": self.citations,
            "usage": vars(self.usage),
            "cost_usd": self.cost,
            "latency_ms": round(self.latency_ms, 1),
        }
        if include_context:
            body["contexts"] = self.contexts  # passage text, same order as citations
        return body


class RagPipeline:
    def __init__(
        self,
        config: PipelineConfig,
        embedder: Embedder,
        store: VectorStore,
        generator: Generator,
        pricing: Pricing | None = None,
    ) -> None:
        self.config = config
        self.embedder = embedder
        self.store = store
        self.generator = generator
        self.pricing = pricing

    def ingest(self, source: str, text: str) -> list[str]:
        """Chunk, embed and upsert one document. Returns the vector keys written."""
        chunks = chunk_document(source, text, self.config.chunking)
        if not chunks:
            return []
        result = self.embedder.embed([c.text for c in chunks])
        self.store.upsert(
            [
                Record(
                    key=c.key,
                    vector=vector,
                    metadata={"source": c.source, "chunk": c.index, "text": c.text},
                )
                for c, vector in zip(chunks, result.vectors, strict=True)
            ]
        )
        return [c.key for c in chunks]

    def retrieve(self, question: str, top_k: int | None = None) -> tuple[list[Hit], int]:
        result = self.embedder.embed([question])
        k = top_k or self.config.retrieval.top_k
        hits = [
            h for h in self.store.query(result.vectors[0], k) if h.score >= self.config.retrieval.min_score
        ]
        return hits, result.input_tokens

    def answer(self, question: str, top_k: int | None = None) -> Answer:
        started = time.perf_counter()
        hits, embedding_tokens = self.retrieve(question, top_k)
        contexts = [str(h.metadata.get("text", "")) for h in hits]
        gen_cfg = self.config.generation
        generation = self.generator.generate(
            question=question,
            contexts=contexts,
            system=gen_cfg.system_prompt,
            prompt=build_prompt(question, contexts),
            max_tokens=gen_cfg.max_output_tokens,
            temperature=gen_cfg.temperature,
        )
        usage = Usage(embedding_tokens, generation.input_tokens, generation.output_tokens)
        cost: dict[str, float] = {}
        if self.pricing is not None:
            cost = self.pricing.estimate(
                usage,
                embedding_model=self.config.embedding.model_id,
                generation_model=gen_cfg.model_id,
            ).to_dict()
        return Answer(
            question=question,
            answer=generation.text,
            citations=[
                {
                    "rank": rank,
                    "source": h.metadata.get("source", ""),
                    "chunk": h.metadata.get("chunk"),
                    "score": round(h.score, 4),
                }
                for rank, h in enumerate(hits, start=1)
            ],
            contexts=contexts,
            usage=usage,
            cost=cost,
            latency_ms=(time.perf_counter() - started) * 1000,
        )
