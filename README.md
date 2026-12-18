# evalgate-rag

**Eval-gated serverless RAG on AWS.** Modular Terraform and GitHub Actions for a retrieval-augmented
generation (RAG) platform where *every pull request is scored* for retrieval quality, answer quality
and cost per query, and merges or deploys are **blocked automatically** when any of them regress.

[![CI](https://github.com/sushovan-gh/evalgate-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/sushovan-gh/evalgate-rag/actions/workflows/ci.yml)
[![Eval gate](https://github.com/sushovan-gh/evalgate-rag/actions/workflows/eval-gate.yml/badge.svg)](https://github.com/sushovan-gh/evalgate-rag/actions/workflows/eval-gate.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

---

## Try it locally in 2 minutes

No AWS account, API keys or model downloads: local mode runs the same pipeline on a FAISS
index with offline providers, behind a FastAPI equivalent of the Lambda, plus a Streamlit demo.

```bash
git clone https://github.com/sushovan-gh/evalgate-rag.git && cd evalgate-rag
python3 -m venv .venv && . .venv/bin/activate
make install-local    # pip install -e '.[dev,local,demo]'
make local            # ingest eval/corpus into FAISS, serve POST /query on http://127.0.0.1:8080
make demo             # second terminal: Streamlit UI on http://localhost:8503
```

```bash
curl -s localhost:8080/query -H 'Content-Type: application/json' \
  -d '{"question": "How often are encryption keys rotated?", "top_k": 2}'
evalgate run --api-url http://127.0.0.1:8080 --no-sign   # the eval gate against the local API
make local-eval                                          # or in-process: evalgate run --mode local
```

Prefer containers? `docker compose up` starts the API and the demo; the repository also opens
in a dev container (`.devcontainer/`) with ports 8080 and 8503 forwarded. The demo's **Ask** tab
shows the answer, cited chunks with scores, tokens and estimated AWS cost per query; the
**Report** tab shows metrics against thresholds and baseline and can run a mock eval with a
"bad PR" profile. Real local models (sentence-transformers embeddings, Ollama or any
OpenAI-compatible endpoint for generation) are one environment variable away; see
[docs/local.md](docs/local.md).

---

## The problem

RAG systems fail quietly. A pull request that changes chunk size, `top_k`, the embedding model,
the prompt or the generation model still compiles, its unit tests pass and `terraform plan`
looks harmless, yet answers can get worse or each query can become ten times more expensive.
Teams usually find out from users or from the monthly bill.

Infrastructure-as-code pipelines validate *syntax and policy*. They do not validate *behaviour*.

## The idea: an eval gate in front of every deploy

`evalgate-rag` treats retrieval quality and unit economics as first-class CI signals, exactly
like tests and security scans:

1. **One source of truth.** `config/pipeline.yaml` defines chunking, embedding, retrieval and
   generation. Terraform serialises that file into the Lambda functions' environment, and the
   eval harness loads the *same* file. What is evaluated is what is deployed.
2. **Golden set.** `eval/golden.jsonl` holds questions, the documents that should be retrieved
   and reference answers over a small corpus (`eval/corpus/`).
3. **Metrics on every PR.** recall@k, MRR, faithfulness, answer relevance (optional LLM judge),
   token usage, p95 latency and **estimated cost per query** from `config/pricing.yaml`.
4. **Gate.** `eval/thresholds.yaml` defines absolute floors/ceilings and maximum regressions
   against `eval/baseline.json` taken from the *target branch*. Any failure fails the required
   check, posts a report on the PR and stops the deploy workflow before `terraform apply`.
5. **Offline by default.** A deterministic mock mode (hashing embedder, in-memory index,
   extractive generator) needs no AWS account or credentials, so the gate runs on forks and on
   day one. With AWS configured, a live job repeats the eval against Amazon Bedrock.

```text
$ evalgate run --profile eval/profiles/expensive-model.yaml
FAIL: Eval gate failed · mode mock · 28 golden questions
| Recall@k           | 1.000     | +0.000   | PASS |
| Answer relevance   | 0.887     | +0.000   | PASS |
| Cost / query (USD) | $0.001264 | +1654.4% | FAIL |   <- larger model + top_k 8, blocked
```

## Architecture

```mermaid
flowchart LR
  subgraph GitHub
    PR[Pull request] --> CI[CI: ruff, pytest,<br/>fmt, validate, tflint,<br/>checkov, actionlint]
    PR --> GATE{{Eval gate<br/>quality + cost}}
    PR --> PLAN[terraform plan]
    GATE -->|pass| MERGE[Merge to main]
    MERGE --> APPLYDEV[apply dev]
    APPLYDEV -->|environment approval| APPLYPROD[apply prod]
  end

  APPLYDEV -. OIDC, no stored keys .-> AWS
  APPLYPROD -. OIDC .-> AWS

  subgraph AWS[AWS account]
    direction LR
    S3[(S3 documents<br/>docs/ prefix)] -->|ObjectCreated / Removed| ING[Lambda: ingest<br/>chunk + embed]
    ING -->|Titan Embeddings| BR[Amazon Bedrock]
    ING --> VS[(Vector store<br/>S3 Vectors default<br/>or OpenSearch Serverless)]
    ING -. failures .-> DLQ[(SQS DLQ)]
    CLIENT[Client, SigV4] --> API[API Gateway<br/>HTTP API, POST /query]
    API --> QRY[Lambda: query<br/>retrieve + generate]
    QRY --> VS
    QRY -->|Nova via Converse| BR
    QRY -->|EMF metrics: latency,<br/>tokens, cost| CW[CloudWatch dashboard,<br/>alarms, Budgets]
  end
```

More detail: [docs/architecture.md](docs/architecture.md) ·
[docs/eval-gate.md](docs/eval-gate.md) · [docs/cost.md](docs/cost.md) ·
[docs/extending.md](docs/extending.md) · [ADRs](docs/adr/)

## Quickstart (no AWS needed)

```bash
git clone https://github.com/sushovan-gh/evalgate-rag.git && cd evalgate-rag
python3 -m venv .venv && . .venv/bin/activate
make install          # pip install -e '.[dev]'
make test             # unit tests
make eval             # the same offline gate CI runs; writes reports/report.md and report.json
make eval-degraded    # a "bad PR" profile: watch the gate fail on recall, MRR and relevance
```

Try a change yourself: set `retrieval.top_k: 1` in `config/pipeline.yaml` and run `make eval`.
If you intentionally accept a new quality/cost level, run `make eval-baseline` and commit the
updated `eval/baseline.json` in the same PR so reviewers see the trade-off.

## Deploy to AWS

Prerequisites: Terraform >= 1.10, an AWS account with Bedrock model access for
`amazon.titan-embed-text-v2:0` and `amazon.nova-lite-v1:0` in a region that offers S3 Vectors
(e.g. `us-east-1`).

```bash
# 1. One-time bootstrap (admin credentials, local state): state bucket + GitHub OIDC roles
cd infra/bootstrap
cp terraform.tfvars.example terraform.tfvars   # set github_owner / github_repo
terraform init && terraform apply

# 2. Configure GitHub (Settings -> Secrets and variables -> Actions -> Variables)
#    Repository variables: AWS_ROLE_ARN=<plan_role_arn>  TF_STATE_BUCKET=<state_bucket>
#    Environments dev and prod, each with AWS_DEPLOY_ROLE_ARN=<apply_role_arn>
#    Add required reviewers to the prod environment.

# 3. Deploy (CI does this on merge; locally:)
cd ../envs/dev
cp backend.hcl.example backend.hcl            # set the bucket from step 1
terraform init -backend-config=backend.hcl && terraform apply

# 4. Index documents and query the deployed API with the eval harness
aws s3 sync ../../../eval/corpus "$(terraform output -raw documents_upload_uri)"
cd ../../.. && evalgate run --api-url "$(terraform -chdir=infra/envs/dev output -raw query_url)" \
  --baseline eval/baseline.live.json --out reports-dev
```

Until `AWS_ROLE_ARN` and `TF_STATE_BUCKET` are set, every AWS job in the workflows is skipped
and the pipelines stay green, so the repository is fully usable without an AWS account.

## Repository layout

```text
config/                 pipeline.yaml (runtime behaviour), pricing.yaml (cost model)
eval/                   golden.jsonl, corpus/, thresholds.yaml, baseline.json, profiles/
src/evalgate_rag/       Lambda code: chunking, embeddings, vector stores, generation, handlers
src/evalgate_rag/local/ local mode: FAISS-backed service, FastAPI app, local providers, CLI
demo/                   Streamlit demo (ask questions, inspect eval reports)
src/evalgate/           eval harness and gate CLI (`evalgate run`)
tests/                  pytest suite (no network, no AWS)
infra/modules/          reusable Terraform modules (see below)
infra/envs/{dev,prod}/  environment roots (S3 backend, default tags, sizing)
infra/bootstrap/        remote state bucket + GitHub OIDC roles
.github/workflows/      ci.yml, eval-gate.yml, deploy.yml
docs/                   architecture, eval gate, cost, local mode, extending, ADRs
Dockerfile, docker-compose.yml, .devcontainer/   local mode in containers
```

## Terraform modules

| Module | Purpose | Key resources |
|---|---|---|
| [`rag-platform`](infra/modules/rag-platform) | Composition of everything below; reads `config/*.yaml` | — |
| [`vector-store-s3vectors`](infra/modules/vector-store-s3vectors) | Default vector store, no idle cost | `aws_s3vectors_vector_bucket`, `aws_s3vectors_index` |
| [`vector-store-opensearch`](infra/modules/vector-store-opensearch) | Swappable alternative for hybrid search / scale | OpenSearch Serverless collection + policies |
| [`ingestion`](infra/modules/ingestion) | S3 upload → chunk → embed → upsert, deletes on remove | S3 bucket, Lambda, S3 notification, SQS DLQ |
| [`rag-api`](infra/modules/rag-api) | `POST /query`: retrieve + generate with citations | API Gateway HTTP API (IAM auth, throttling), Lambda |
| [`observability`](infra/modules/observability) | Dashboard, alarms, optional budget | CloudWatch dashboard/alarms, SNS, AWS Budgets |
| [`python-lambda`](infra/modules/python-lambda) | Packaging + least-privilege role + logs + X-Ray | Lambda, IAM role, log group |
| [`github-oidc`](infra/modules/github-oidc) | Keyless CI: read-only plan role, environment-bound apply role | IAM OIDC provider, roles |

Both vector-store modules export the same contract (`backend`, `lambda_environment`,
`read_policy_json`, `write_policy_json`), so switching is one variable:
`vector_store_backend = "opensearch"`. The Lambda code reads `VECTOR_STORE_BACKEND` and needs
no change.

### Main inputs of `rag-platform`

| Variable | Default | Description |
|---|---|---|
| `name_prefix` | — | Prefix for all resource names, e.g. `evalgate-dev` |
| `environment` | — | Environment name, used in tags and metric dimensions |
| `vector_store_backend` | `s3vectors` | `s3vectors` or `opensearch` |
| `api_authorization_type` | `AWS_IAM` | `AWS_IAM` (SigV4) or `NONE` (demos only) |
| `api_throttling_burst_limit` / `_rate_limit` | `20` / `10` | Stage throttling |
| `query_reserved_concurrency` | `10` | Hard cap on concurrent queries (spend guard rail) |
| `daily_estimated_cost_threshold_usd` | `5` | Alarm on summed per-request cost estimates |
| `monthly_budget_usd` | `null` | Optional AWS Budgets limit filtered by the `Project` tag |
| `alarm_email` | `null` | Optional email subscription for alarms |
| `log_retention_days` | `30` | Retention for every log group |
| `force_destroy` | `false` | Allow deleting non-empty buckets (dev) |

Outputs: `query_url`, `documents_upload_uri`, `dashboard_url`, `alarm_topic_arn`,
`pipeline_config_sha256` and more; see each module's `outputs.tf`.

## Workflows

| Workflow | Trigger | What it does |
|---|---|---|
| `ci.yml` | PR, push | ruff, pytest, `terraform fmt`/`validate` for every module and root, tflint, checkov, actionlint |
| `eval-gate.yml` | PR, push | Offline eval vs. the target branch's baseline, job summary, sticky PR comment, artifact; optional live Bedrock eval via OIDC |
| `deploy.yml` | PR (infra/config/code paths), push to main | Eval gate, then `plan` on PRs (read-only role), `apply` to dev on main, prod after environment approval |

## Cost notes

With the default S3 Vectors backend there is **no provisioned capacity**: an idle dev stack costs
a few dollars per month at most (CloudWatch alarms and custom metrics, often inside the free tier), and the committed configuration is
estimated at about **$0.07 per 1,000 queries** (Nova Lite + Titan v2 + Lambda/API Gateway). The
OpenSearch Serverless backend has an OCU minimum that runs to hundreds of dollars per month even
when idle. Numbers, assumptions and guard rails: [docs/cost.md](docs/cost.md).

## Extending

Add a vector store, swap models, add metrics, plug in a reranker or an LLM judge, or make the
gate stricter. See [docs/extending.md](docs/extending.md) and [CONTRIBUTING.md](CONTRIBUTING.md).

## Security

No long-lived AWS keys: GitHub Actions uses OIDC with a read-only role for PRs and an
environment-bound deploy role. The query API uses IAM (SigV4) authorization by default. See
[SECURITY.md](SECURITY.md) to report a vulnerability.

## License

[Apache License 2.0](LICENSE) · Copyright 2026 Sushovan Mandal

## Citation

If you use this repository in your work, please cite:

```bibtex
@misc{mandal2026evalgaterag,
  author       = {Sushovan Mandal},
  title        = {Ordinary CI Is Not Enough for RAG: An Empirical Study of Evaluation Gates for Quality and Cost Regressions},
  year         = {2026},
  howpublished = {\url{https://github.com/sushovan-gh/evalgate-rag}}
}
```
