"""Optional LLM-as-judge: a Bedrock chat model (Converse API) or an OpenAI-compatible endpoint."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from typing import Any

JUDGE_PROMPT = """You are grading a retrieval-augmented answer. Reply with JSON only:
{{"faithfulness": <1-5>, "relevance": <1-5>}}

faithfulness: 5 = every claim is supported by the context, 1 = mostly unsupported.
relevance: 5 = fully answers the question consistent with the reference, 1 = off-topic or wrong.

Question: {question}
Reference answer: {reference}
Context:
{context}
Answer to grade: {answer}
"""


def parse_judge_scores(text: str) -> dict[str, float]:
    """Parse the judge's JSON reply into 0..1 scores (1-5 ratings, clamped, mapped linearly)."""
    match = re.search(r"\{.*?\}", text, re.DOTALL)
    if not match:
        raise ValueError(f"Judge returned no JSON: {text[:200]!r}")
    scores = json.loads(match.group(0))

    def scale(value: Any) -> float:
        return (min(5.0, max(1.0, float(value))) - 1) / 4

    return {
        "faithfulness": scale(scores["faithfulness"]),
        "answer_relevance": scale(scores["relevance"]),
    }


class BedrockJudge:
    def __init__(self, model_id: str, client: Any | None = None) -> None:
        self.model_id = model_id
        if client is None:
            import boto3

            client = boto3.client("bedrock-runtime")
        self._client = client

    def score(
        self, *, question: str, answer: str, reference: str, contexts: Sequence[str]
    ) -> dict[str, float]:
        prompt = JUDGE_PROMPT.format(
            question=question, reference=reference, context="\n---\n".join(contexts), answer=answer
        )
        response = self._client.converse(
            modelId=self.model_id,
            messages=[{"role": "user", "content": [{"text": prompt}]}],
            inferenceConfig={"maxTokens": 100, "temperature": 0.0},
        )
        text = "".join(b.get("text", "") for b in response["output"]["message"]["content"])
        return parse_judge_scores(text)


class OpenAICompatibleJudge:
    """LLM-as-judge against any OpenAI-compatible endpoint, e.g. a local Ollama model.

    Small local judges are noisy and can favour answers that look like their own outputs; use
    them for relative comparisons between runs scored by the same judge, not as absolute truth.
    """

    def __init__(self, base_url: str, model: str, timeout_s: float = 120.0, max_tokens: int = 60) -> None:
        from evalgate_rag.local.providers import OpenAICompatibleGenerator

        self.model = model
        self.max_tokens = max_tokens
        self._generator = OpenAICompatibleGenerator(base_url, model, timeout_s=timeout_s)

    def score(
        self, *, question: str, answer: str, reference: str, contexts: Sequence[str]
    ) -> dict[str, float]:
        prompt = JUDGE_PROMPT.format(
            question=question, reference=reference, context="\n---\n".join(contexts), answer=answer
        )
        generation = self._generator.generate(
            question=question,
            contexts=contexts,
            system="You are a strict grader. Reply with JSON only.",
            prompt=prompt,
            max_tokens=self.max_tokens,
            temperature=0.0,
        )
        return parse_judge_scores(generation.text)
