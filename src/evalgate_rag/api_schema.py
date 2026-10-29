"""Request validation shared by the Lambda query handler and the local HTTP API.

Both entry points accept the same body, so a client (the eval harness, the demo, curl) can talk
to either one without changes::

    {"question": "...", "top_k": 4, "include_context": false}
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

MAX_QUESTION_CHARS = 2000
MAX_TOP_K = 20


@dataclass(frozen=True)
class QueryRequest:
    question: str
    top_k: int | None = None
    include_context: bool = False


def validate_query(payload: Any) -> QueryRequest:
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object")
    question = payload.get("question")
    if not isinstance(question, str) or not question.strip():
        raise ValueError("'question' must be a non-empty string")
    if len(question) > MAX_QUESTION_CHARS:
        raise ValueError(f"'question' must be at most {MAX_QUESTION_CHARS} characters")
    top_k = payload.get("top_k")
    if top_k is not None and (
        isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= MAX_TOP_K
    ):
        raise ValueError(f"'top_k' must be an integer between 1 and {MAX_TOP_K}")
    include_context = payload.get("include_context", False)
    if not isinstance(include_context, bool):
        raise ValueError("'include_context' must be a boolean")
    return QueryRequest(question.strip(), top_k, include_context)
