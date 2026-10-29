from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def repo_root() -> Path:
    return ROOT


class StubBedrock:
    """Minimal bedrock-runtime stand-in recording calls."""

    def __init__(self, dims: int = 8, answer: str = "Stub answer [1].") -> None:
        self.dims = dims
        self.answer = answer
        self.invocations: list[dict] = []
        self.conversations: list[dict] = []

    def invoke_model(self, **kwargs):
        self.invocations.append(kwargs)
        body = json.loads(kwargs["body"])
        vector = [float(len(body["inputText"]) % 7 + i) for i in range(body["dimensions"])]
        payload = {"embedding": vector, "inputTextTokenCount": 5}
        return {"body": io.BytesIO(json.dumps(payload).encode())}

    def converse(self, **kwargs):
        self.conversations.append(kwargs)
        return {
            "output": {"message": {"content": [{"text": self.answer}]}},
            "usage": {"inputTokens": 100, "outputTokens": 10},
        }


@pytest.fixture
def stub_bedrock() -> StubBedrock:
    return StubBedrock()
