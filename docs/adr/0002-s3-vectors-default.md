# ADR 0002: Amazon S3 Vectors as the default vector store

- Status: Accepted
- Date: 2026-10-28

## Context

A reference implementation should be cheap to run in personal and dev accounts, scale to
zero, and still allow teams to choose a richer search engine. Options considered: Amazon S3
Vectors, Amazon OpenSearch Serverless (vector collection), Aurora PostgreSQL with pgvector,
and Bedrock Knowledge Bases.

## Decision

- Default to **S3 Vectors** (`aws_s3vectors_vector_bucket` + `aws_s3vectors_index`, cosine,
  float32, dimension from `pipeline.yaml`). It has no provisioned capacity and is billed for
  storage and requests only.
- Ship **OpenSearch Serverless** as a drop-in alternative module behind the same output
  contract, selected with `vector_store_backend = "opensearch"`.
- Implement chunking, embedding and retrieval in the Lambda code rather than using Bedrock
  Knowledge Bases, so every knob that affects quality lives in `pipeline.yaml` and is
  evaluated by the gate.

## Consequences

- Positive: idle cost is near zero; `terraform destroy` leaves nothing billing.
- Positive: the module contract makes the backend a one-line change and documents how to add
  others (pgvector, a third-party service).
- Negative: S3 Vectors offers similarity search with metadata filtering, not hybrid
  keyword + vector search; workloads that need it should use the OpenSearch module.
- Negative: OpenSearch Serverless has a minimum OCU charge; the docs call this out.
- Negative: owning the ingestion code means owning its retries and idempotency (handled with
  deterministic chunk keys, per-document manifests and a DLQ).
