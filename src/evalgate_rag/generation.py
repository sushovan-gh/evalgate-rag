"""Answer generation: prompt assembly plus Bedrock and offline generators."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from .text import content_terms, estimate_tokens, split_sentences


@dataclass
class Generation:
    text: str
    input_tokens: int
    output_tokens: int


class Generator(Protocol):
    def generate(
        self,
        *,
        question: str,
        contexts: Sequence[str],
        system: str,
        prompt: str,
        max_tokens: int,
        temperature: float,
    ) -> Generation: ...


def build_prompt(question: str, contexts: Sequence[str]) -> str:
    numbered = "\n\n".join(f"[{i}] {text}" for i, text in enumerate(contexts, start=1))
    return f"Context passages:\n\n{numbered}\n\nQuestion: {question}\n\nAnswer:"


class BedrockGenerator:
    """Any Bedrock chat model through the model-agnostic Converse API."""

    def __init__(self, model_id: str, client: Any | None = None) -> None:
        self.model_id = model_id
        if client is None:
            import boto3

            client = boto3.client("bedrock-runtime")
        self._client = client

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
        response = self._client.converse(
            modelId=self.model_id,
            system=[{"text": system}],
            messages=[{"role": "user", "content": [{"text": prompt}]}],
            inferenceConfig={"maxTokens": max_tokens, "temperature": temperature},
        )
        blocks = response["output"]["message"]["content"]
        text = "".join(block.get("text", "") for block in blocks).strip()
        usage = response.get("usage", {})
        return Generation(
            text=text,
            input_tokens=int(usage.get("inputTokens", estimate_tokens(system + prompt))),
            output_tokens=int(usage.get("outputTokens", estimate_tokens(text))),
        )


class ExtractiveGenerator:
    """Offline stand-in for an LLM: returns the context sentences that best match the question.

    It is deterministic and credential-free, which makes it suitable for the PR eval gate in mock
    mode. Because it can only quote what retrieval returned, answer quality in mock mode tracks
    retrieval and chunking quality, which are the parts of the system a pull request usually changes.
    """

    def __init__(self, max_sentences: int = 2) -> None:
        self.max_sentences = max_sentences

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
        q_terms = set(content_terms(question))
        candidates: list[tuple[float, int, int, str]] = []
        for c_index, context in enumerate(contexts):
            for s_index, sentence in enumerate(split_sentences(context)):
                terms = set(content_terms(sentence))
                if not terms:
                    continue
                overlap = len(q_terms & terms)
                score = overlap / (len(q_terms) or 1) + 0.01 * overlap / len(terms)
                candidates.append((score, c_index, s_index, sentence))
        candidates.sort(key=lambda c: (-c[0], c[1], c[2]))
        chosen = [c for c in candidates[: self.max_sentences] if c[0] > 0]
        if not chosen:
            text = "I do not know based on the provided context."
        else:
            chosen.sort(key=lambda c: (c[1], c[2]))
            text = " ".join(f"{sentence} [{c_index + 1}]" for _, c_index, _, sentence in chosen)
        words = text.split()
        if len(words) > max_tokens:  # crude cap, mirrors maxTokens on a real model
            text = " ".join(words[:max_tokens])
        return Generation(
            text=text,
            input_tokens=estimate_tokens(system) + estimate_tokens(prompt),
            output_tokens=estimate_tokens(text),
        )
