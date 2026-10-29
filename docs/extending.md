# Extending evalgate-rag

## Change the pipeline

Edit `config/pipeline.yaml` and run `make eval`. The PR shows the effect on every metric and on
cost. Embedding dimension changes also change the vector index (Terraform replaces it), so
re-ingest the corpus after applying.

## Use a different Bedrock model

1. Set `embedding.model_id` or `generation.model_id` (cross-region inference profile ids such
   as `us.amazon.nova-lite-v1:0` are supported; IAM grants the profile and its underlying
   foundation models).
2. Add the model's prices to `config/pricing.yaml`, otherwise the estimate is incomplete
   (inference-profile ids are priced like their base model).
3. Enable model access in the Bedrock console for the target account and region.

Generation uses the Converse API, so most Bedrock chat models work without code changes.
Embedding request bodies are model-specific; add a class next to `BedrockEmbedder` in
`src/evalgate_rag/embeddings.py` for other families.

## Add a vector store

1. Create `infra/modules/vector-store-<name>` with the four contract outputs (`backend`,
   `lambda_environment`, `read_policy_json`, `write_policy_json`).
2. Implement the `VectorStore` protocol in `src/evalgate_rag/vectorstores/<name>.py` and
   select it in `from_env()` in `vectorstores/__init__.py`.
3. Add the backend to the `vector_store_backend` validation and the `count` selection in
   `rag-platform`, and add the module to the CI validate matrix.

## Add a local provider or store

Local mode ([local.md](local.md)) keeps the same `Embedder`, `Generator` and `VectorStore`
protocols as the Lambda, so a new local backend is a small class plus one registry entry:

1. **Embeddings:** implement `dimensions` and `embed(texts) -> EmbeddingResult` (vectors plus
   an input token count) in `src/evalgate_rag/local/providers.py`, add its name to
   `EMBEDDING_PROVIDERS` in `config.py`, and return it from `build_embedder()`. Also extend
   `embedder_identity()` so a model change triggers an index rebuild.
2. **Generation:** implement `generate(...) -> GenerationResult` and register it in
   `GENERATION_PROVIDERS` and `build_generator()`. Read secrets from environment variables
   only and keep them out of `__repr__` and error messages (see `OpenAICompatibleGenerator`).
3. **Vector store:** implement `upsert`, `query` and `delete` (see
   `vectorstores/faiss_store.py`, including `save()`/`open()` if it persists), add the name
   to `LOCAL_VECTOR_STORES` and construct it in `LocalRag` (`local/service.py`).
4. Heavy dependencies go into an optional extra in `pyproject.toml` and are imported lazily,
   so the Lambda package and the default offline mode stay dependency-free. Tests use
   `pytest.importorskip` for them and fakes for network endpoints (see `tests/test_local_mode.py`).

The `local:` config section is excluded from the fingerprint and from the Terraform-rendered
Lambda configuration, so local choices never change a deployment or the eval baseline.

## Add a metric or a gate rule

Add the metric to `src/evalgate/metrics.py`, aggregate it in `runner.py`, add it to
`GATED_METRICS` in `cli.py` if it should be gated, and give it limits in `eval/thresholds.yaml`. Add a unit
test with a hand-computed expected value.

## Grow the golden set

Append lines to `eval/golden.jsonl` and documents to `eval/corpus/`. Good golden questions are
specific, have one unambiguous source, and include a few "not in the corpus" questions whose
reference answer is a refusal. Refresh the baseline in the same PR.

## Production hardening checklist

These are deliberately left as options to keep the reference small and cheap:

- **Customer-managed KMS keys** for the buckets, SQS, SNS, CloudWatch Logs and the vector
  store (the checkov skips in `.checkov.yaml` mark each place).
- **Lambda code signing** with AWS Signer, enforced through a code-signing config.
- **VPC deployment** with interface endpoints for Bedrock, S3, S3 Vectors and CloudWatch,
  and a VPC-only OpenSearch Serverless network policy.
- **AWS WAF** in front of a REST API or CloudFront if the API is exposed to browsers;
  a JWT or Lambda authorizer for end-user identity.
- **Bedrock Guardrails** on the generation call for content filtering and PII redaction.
- **Provisioned concurrency** for the query function if cold starts matter.
- **Least-privilege deploy role**: replace `PowerUserAccess` on the apply role with a policy
  limited to the services this stack uses (Lambda, API Gateway, S3, S3 Vectors, SQS, SNS,
  CloudWatch, Budgets, OpenSearch Serverless).
- **Separate AWS accounts** per environment, each with its own OIDC roles and state bucket.
