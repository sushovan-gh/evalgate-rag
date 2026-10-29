# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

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
