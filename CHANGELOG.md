# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Local mode without AWS: FAISS vector store (`vectorstores/faiss_store.py`) with atomic
  persistence, incremental corpus sync, FastAPI `POST /query` matching the Lambda contract,
  and the `evalgate-local` CLI (`ingest`, `query`, `serve`). Offline providers by default;
  optional sentence-transformers embeddings and Ollama or OpenAI-compatible generation,
  selected in the `local:` section of `config/pipeline.yaml` or via environment variables.
- `evalgate run --mode local`, and `--no-sign` over plain HTTP for local APIs. The query API
  accepts `include_context` so HTTP evals score faithfulness on the retrieved passages.
- Streamlit demo (`demo/app.py`): ask questions with citations, scores, tokens and cost; view
  eval reports against thresholds and baseline and run a mock eval per profile.
- Dockerfile, `docker-compose.yml`, dev container, `make install-local|local|demo|local-eval|docker-up`,
  optional extras `local`, `local-ml` and `demo`, and CI jobs for local end to end and the image.
- `report.json` includes the baseline used by the gate.
- Serverless RAG data plane: S3 ingestion with chunking and Titan V2 embeddings, query API
  on API Gateway HTTP API + Lambda with Nova generation via the Bedrock Converse API.
- Terraform modules: `rag-platform`, `vector-store-s3vectors`, `vector-store-opensearch`,
  `ingestion`, `rag-api`, `observability`, `python-lambda`, `github-oidc`; `dev` and `prod`
  roots; `bootstrap` root for state and OIDC roles.
- `evalgate` harness: recall@k, MRR, faithfulness, answer relevance, latency and cost per
  query; offline mock mode, live Bedrock mode, deployed-API mode, optional LLM judge.
- Quality and cost gate with absolute thresholds and baseline regression limits.
- GitHub Actions: CI (ruff, pytest, fmt, validate, tflint, checkov, actionlint), eval gate
  with PR report, OIDC plan on PRs and gated apply to dev and prod.
- Documentation: architecture, eval gate, cost model, extension guide and ADRs.

### Changed

- Terraform drops the `local:` section before passing `pipeline.yaml` to the Lambda functions,
  and the config fingerprint excludes it.
