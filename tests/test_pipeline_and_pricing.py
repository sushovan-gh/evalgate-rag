import json

import pytest

from evalgate_rag.config import PipelineConfig, deep_merge
from evalgate_rag.embeddings import HashingEmbedder
from evalgate_rag.generation import BedrockGenerator, ExtractiveGenerator, build_prompt
from evalgate_rag.pipeline import RagPipeline
from evalgate_rag.pricing import Pricing, Usage
from evalgate_rag.vectorstores import InMemoryVectorStore

PRICING = Pricing(
    {
        "models": {
            "amazon.titan-embed-text-v2:0": {"input_per_1k": 0.00002},
            "amazon.nova-lite-v1:0": {"input_per_1k": 0.00006, "output_per_1k": 0.00024},
        },
        "infrastructure_per_query_usd": {"lambda": 0.00001},
    }
)


def make_pipeline():
    config = PipelineConfig()
    return RagPipeline(config, HashingEmbedder(128), InMemoryVectorStore(), ExtractiveGenerator(), PRICING)


def test_pipeline_ingest_and_answer_with_citations():
    pipeline = make_pipeline()
    pipeline.ingest("security.md", "# Security\n\nEncryption keys are rotated every 90 days.")
    pipeline.ingest("billing.md", "# Billing\n\nThe Pro plan costs 6 dollars per month.")
    answer = pipeline.answer("How often are encryption keys rotated?")
    assert "90 days" in answer.answer
    assert answer.retrieved_sources[0] == "security.md"
    assert answer.cost["total_usd"] > 0
    assert set(answer.to_dict()) == {"answer", "citations", "usage", "cost_usd", "latency_ms"}


def test_extractive_generator_refuses_without_overlap():
    gen = ExtractiveGenerator().generate(
        question="zebra?", contexts=["Nothing related."], system="s", prompt="p", max_tokens=50, temperature=0
    )
    assert "do not know" in gen.text


def test_build_prompt_numbers_passages():
    prompt = build_prompt("Q?", ["alpha", "beta"])
    assert "[1] alpha" in prompt and "[2] beta" in prompt and prompt.endswith("Answer:")


def test_bedrock_generator_uses_converse(stub_bedrock):
    gen = BedrockGenerator("amazon.nova-lite-v1:0", client=stub_bedrock).generate(
        question="q", contexts=["c"], system="sys", prompt="p", max_tokens=99, temperature=0.0
    )
    assert gen.text == "Stub answer [1]." and gen.input_tokens == 100 and gen.output_tokens == 10
    call = stub_bedrock.conversations[0]
    assert call["system"] == [{"text": "sys"}] and call["inferenceConfig"]["maxTokens"] == 99


def test_pricing_estimate_and_inference_profile_prefix():
    cost = PRICING.estimate(
        Usage(1000, 1000, 1000),
        embedding_model="amazon.titan-embed-text-v2:0",
        generation_model="us.amazon.nova-lite-v1:0",
    )
    assert cost.total_usd == pytest.approx(0.00002 + 0.00006 + 0.00024 + 0.00001)
    with pytest.raises(KeyError):
        PRICING.estimate(Usage(), embedding_model="x", generation_model="unknown-model")


def test_config_from_env_round_trip_and_fingerprint():
    cfg = PipelineConfig.from_mapping({"retrieval": {"top_k": 7}})
    env = {"PIPELINE_CONFIG": json.dumps(cfg.to_dict())}
    assert PipelineConfig.from_env(env) == cfg
    assert cfg.fingerprint() != PipelineConfig().fingerprint()
    assert PipelineConfig.from_env({}) == PipelineConfig()


def test_config_validation_and_merge():
    with pytest.raises(ValueError):
        PipelineConfig.from_mapping({"retrieval": {"top_k": 0}})
    assert deep_merge({"a": {"b": 1, "c": 2}}, {"a": {"b": 3}}) == {"a": {"b": 3, "c": 2}}
