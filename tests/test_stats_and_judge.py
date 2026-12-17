import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from evalgate import stats
from evalgate.judge import BedrockJudge, OpenAICompatibleJudge, parse_judge_scores


def test_bootstrap_ci_is_deterministic_and_brackets_the_mean():
    values = [1.0, 0.0, 1.0, 1.0, 0.0, 1.0, 1.0, 1.0, 0.0, 1.0]
    a = stats.bootstrap_ci(values, n_boot=500, seed=7)
    b = stats.bootstrap_ci(values, n_boot=500, seed=7)
    assert a == b
    assert a.low <= a.mean <= a.high and a.mean == pytest.approx(0.7)
    assert 0 < a.std_error < 0.3
    constant = stats.bootstrap_ci([0.5] * 20, n_boot=200)
    assert constant.low == constant.high == constant.mean == 0.5 and constant.std_error == 0
    with pytest.raises(ValueError):
        stats.bootstrap_ci([])


def test_paired_delta_detects_consistent_drop_only():
    base = [1.0] * 40
    worse = [1.0] * 20 + [0.0] * 20
    drop = stats.paired_delta_ci(worse, base, n_boot=500)
    assert drop.mean == pytest.approx(-0.5) and stats.significant_drop(drop, min_effect=0.1)
    same = stats.paired_delta_ci(base, base, n_boot=200)
    assert not stats.significant_drop(same)
    with pytest.raises(ValueError):
        stats.paired_delta_ci([1.0], [1.0, 0.0])


def test_noise_band_scales_with_variance():
    assert stats.noise_band([0.5] * 30, n_boot=200) == 0
    assert stats.noise_band([0.0, 1.0] * 15, n_boot=500) > stats.noise_band([0.4, 0.6] * 15, n_boot=500)
    assert stats._quantile([0.0, 1.0], 0.5) == 0.5


def test_parse_judge_scores_clamps_and_rejects():
    assert parse_judge_scores('Sure: {"faithfulness": 5, "relevance": 3}') == {
        "faithfulness": 1.0,
        "answer_relevance": 0.5,
    }
    assert parse_judge_scores('{"faithfulness": 9, "relevance": 0}') == {
        "faithfulness": 1.0,
        "answer_relevance": 0.0,
    }
    with pytest.raises(ValueError):
        parse_judge_scores("no json here")


def test_bedrock_judge_uses_converse(stub_bedrock):
    stub_bedrock.answer = '{"faithfulness": 4, "relevance": 2}'
    scores = BedrockJudge("judge-model", client=stub_bedrock).score(
        question="q", answer="a", reference="r", contexts=["c"]
    )
    assert scores == {"faithfulness": 0.75, "answer_relevance": 0.25}
    assert stub_bedrock.conversations[0]["modelId"] == "judge-model"


class _JudgeServer:
    def __init__(self, content: str) -> None:
        self.requests: list[dict] = []
        requests = self.requests

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers["Content-Length"])
                requests.append(json.loads(self.rfile.read(length)))
                data = json.dumps(
                    {"choices": [{"message": {"content": content}}], "usage": {"prompt_tokens": 9}}
                ).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()


def test_openai_compatible_judge_round_trip():
    with _JudgeServer('{"faithfulness": 5, "relevance": 5}') as fake:
        judge = OpenAICompatibleJudge(fake.url, "judge-m")
        scores = judge.score(question="When?", answer="Daily [1].", reference="Daily.", contexts=["Daily."])
    assert scores == {"faithfulness": 1.0, "answer_relevance": 1.0}
    body = fake.requests[0]
    assert body["model"] == "judge-m" and body["temperature"] == 0.0
    assert "Answer to grade: Daily [1]." in body["messages"][1]["content"]
