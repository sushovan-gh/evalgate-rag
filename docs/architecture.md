# Architecture

`evalgate-rag` has three planes that share one configuration file:

| Plane | Where | Responsibility |
|---|---|---|
| **Data plane** | AWS (Lambda, S3, Bedrock, vector store, API Gateway) | Ingest documents and answer questions |
| **Control plane** | Terraform modules + environment roots | Declare, version and promote the data plane |
| **Quality plane** | `src/evalgate`, `eval/`, GitHub Actions | Score every change and block regressions |

```mermaid
flowchart TB
  CFG[config/pipeline.yaml<br/>config/pricing.yaml]
  CFG -->|yamldecode -> PIPELINE_CONFIG / PRICING_CONFIG| TF[Terraform rag-platform]
  CFG -->|load_config| EV[evalgate harness]
  TF --> L1[Lambda ingest]
  TF --> L2[Lambda query]
  EV -->|mock: in-process pipeline| R[(report.md / report.json)]
  EV -->|live: --api-url, SigV4| L2
```

## Local mode

The same `RagPipeline` also runs outside AWS: `evalgate_rag.local` wires it to a FAISS index
on disk, offline or local-model providers and a FastAPI app whose `POST /query` matches the
Lambda contract. The eval harness can target it in-process (`--mode local`) or over HTTP
(`--api-url ... --no-sign`). See [local.md](local.md).

## Request flow: query

1. A client signs `POST /query` with SigV4 (`{"question": "...", "top_k": 4}`); API Gateway
   (HTTP API, `AWS_IAM` authorization, stage throttling) invokes the query Lambda via the
   2.0 payload format.
2. The handler validates input (length limit, `top_k` range) and embeds the question with
   Amazon Titan Text Embeddings V2 (`dimensions` and normalisation from `pipeline.yaml`).
3. The vector store returns the `top_k` nearest chunks (S3 Vectors `QueryVectors`, or a k-NN
   query on OpenSearch Serverless). Chunks below `retrieval.min_score` are dropped.
4. The generator calls the Bedrock **Converse** API (Amazon Nova Lite by default) with the
   system prompt and numbered context passages and returns an answer with `[n]` citations.
5. The response contains the answer, citations (source, score), token usage, latency, the
   estimated cost breakdown and the `config_fingerprint` (SHA-256 of the effective config).
6. The handler emits one **CloudWatch Embedded Metric Format** record (namespace
   `EvalGateRAG`: `Latency`, `InputTokens`, `OutputTokens`, `RetrievedChunks`,
   `EstimatedCostUSD`), so metrics need no extra API calls or agents.

## Request flow: ingestion

1. Documents are uploaded to the `docs/` prefix of the documents bucket (private, versioned,
   SSE-S3, TLS-only bucket policy, lifecycle on old versions).
2. `s3:ObjectCreated:*` and `s3:ObjectRemoved:*` notifications invoke the ingest Lambda
   asynchronously (reserved concurrency caps embedding throughput and spend).
3. On create: the object is read, split into overlapping word windows (`chunk_size`,
   `chunk_overlap`, optional title prefix), embedded and upserted with deterministic keys
   (`<source>#<n>`). A manifest under `manifests/` records the keys written for that
   document, so a shorter re-upload deletes stale chunks.
4. On remove: keys listed in the manifest are deleted from the index and the manifest is
   removed.
5. After the Lambda retry policy is exhausted, failed events go to an SQS dead-letter queue
   that has its own alarm.

## Vector-store contract

Both `vector-store-*` modules expose the same outputs, and the Python package mirrors the
contract with a `VectorStore` protocol (`upsert`, `query`, `delete`):

| Output | Meaning |
|---|---|
| `backend` | `s3vectors` or `opensearch`; becomes `VECTOR_STORE_BACKEND` |
| `lambda_environment` | Map of environment variables the Lambda code needs (bucket/index or endpoint/index) |
| `read_policy_json` | IAM policy for the query function |
| `write_policy_json` | IAM policy for the ingest function |

`rag-platform` instantiates exactly one store with `count` and merges these outputs into the
functions, so a backend swap touches no other module.

## Identity and access

- Each Lambda has its own role: basic execution, X-Ray, plus inline policies scoped to the
  exact bucket prefixes, the vector index and the Bedrock model/inference-profile ARNs in use.
- GitHub Actions authenticates with OIDC. The **plan** role (read-only + state lock) trusts
  `pull_request` and `main`; the **apply** role trusts only the `dev` and `prod` GitHub
  environments and cannot modify the CI roles themselves (see [ADR 0003](adr/0003-github-oidc.md)).
- Terraform state lives in a versioned, encrypted S3 bucket with native S3 lock files
  (`use_lockfile = true`), so no DynamoDB table is needed.

## Observability

The `observability` module creates an SNS topic, a dashboard (latency p50/p95, tokens, cost,
errors, throttles, DLQ depth) and alarms for query errors, ingest errors, API 5xx, p95
latency, summed daily estimated cost and DLQ depth. An optional AWS Budget filtered by the
`Project` cost-allocation tag provides a billing-based backstop. Lambda functions have X-Ray
active tracing and JSON logs with explicit retention.

## Environments

`infra/envs/dev` and `infra/envs/prod` are thin roots: backend, provider with `default_tags`
(`Project`, `Environment`, `ManagedBy`, `CostCenter`, `Repository`), and one `rag-platform`
module call with environment-specific sizing. Prod uses higher throttles, OpenSearch standby
replicas (if that backend is chosen) and a stricter latency alarm. Promotion is the same
commit, applied to dev first and to prod after an environment approval.
