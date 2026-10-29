"""Optional LLM-as-judge for live mode, using any Bedrock chat model via the Converse API."""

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
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            raise ValueError(f"Judge returned no JSON: {text!r}")
        scores = json.loads(match.group(0))
        return {
            "faithfulness": (float(scores["faithfulness"]) - 1) / 4,
            "answer_relevance": (float(scores["relevance"]) - 1) / 4,
        }
