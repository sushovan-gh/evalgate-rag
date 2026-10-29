# Local mode

Local mode runs the production pipeline code (chunking, retrieval, prompt construction, cost
accounting) on a laptop, in a container or in a dev container, without an AWS account. Only the
three pluggable pieces change:

| Piece        | AWS (deployed)                    | Local default (offline)          | Local options                          |
|--------------|-----------------------------------|----------------------------------|----------------------------------------|
| Vector store | S3 Vectors or OpenSearch          | FAISS on disk (`.local/index`)   | `memory` (no persistence)              |
| Embeddings   | Bedrock Titan Text Embeddings V2  | hashing embedder (no downloads)  | `sentence-transformers` (any HF model) |
| Generation   | Bedrock Converse (Nova)           | extractive (quotes the context)  | `ollama`, `openai-compatible`          |
| API          | API Gateway HTTP API + Lambda     | FastAPI `POST /query`            |                                        |

## Commands

```bash
make install-local                 # pip install -e '.[dev,local,demo]'
evalgate-local ingest              # sync eval/corpus into the index (incremental, prunes deletions)
evalgate-local query "How do I export a notebook?" --top-k 2 [--json]
evalgate-local serve               # ingest, then serve on 127.0.0.1:8080 (--host, --port, --no-ingest)
make local                         # ingest + serve
make demo                          # Streamlit on :8503
make local-eval                    # evalgate run --mode local
docker compose up                  # API on :8080 and demo on :8503, index in a named volume
```

Ingestion is incremental: each document's SHA-256 is stored with the index, so unchanged files
are skipped, edited files have their chunks replaced and deleted files are removed
(`--keep-missing` disables pruning). If the embedder, the embedding dimension, the chunking or
the distance metric changes, the index is rebuilt automatically on the next ingest.

## HTTP API

`POST /query` accepts the same body as the Lambda and returns the same JSON, plus
`config_fingerprint`:

```json
{"question": "How often are encryption keys rotated?", "top_k": 2, "include_context": false}
```

The response contains `answer`, `citations` (`rank`, `source`, `chunk`, `score`), `usage`
(embedding, input and output tokens), `cost_usd` and `latency_ms`. `include_context: true` adds
the retrieved passages as `contexts` (the eval harness uses it to score faithfulness). Invalid
input returns `400 {"error": ...}`; internal errors return a generic `500` and are logged
server-side. `GET /healthz` reports the providers and index size; `POST /ingest` re-syncs the
corpus directory.

The cost reported locally is the **estimated cost of serving the same query on AWS**, using
`config/pricing.yaml` and the Bedrock model ids in `config/pipeline.yaml` (shown as
`priced_as` in `/healthz`). Token counts come from the local providers, so they are an
approximation when a local model's tokenizer differs from the Bedrock model's.

## Choosing providers

Defaults live in the `local:` section of `config/pipeline.yaml`. That section is ignored by
Terraform and excluded from the config fingerprint, so changing it never changes what is
deployed or invalidates the baseline. Environment variables override it:

| Variable                        | Meaning                                                      |
|---------------------------------|--------------------------------------------------------------|
| `EVALGATE_VECTOR_STORE`         | `faiss` or `memory`                                          |
| `EVALGATE_INDEX_DIR`            | FAISS index directory                                        |
| `EVALGATE_EMBEDDING_PROVIDER`   | `hashing` or `sentence-transformers`                         |
| `EVALGATE_EMBEDDING_MODEL`      | sentence-transformers model name or path                     |
| `EVALGATE_DEVICE`               | optional torch device for sentence-transformers (`cpu`, `cuda`, `mps`) |
| `EVALGATE_GENERATION_PROVIDER`  | `extractive`, `ollama` or `openai-compatible`                |
| `EVALGATE_LLM_MODEL`            | model name sent to the endpoint                              |
| `EVALGATE_LLM_BASE_URL`         | base URL ending in `/v1` (`/chat/completions` is appended)   |
| `EVALGATE_LLM_API_KEY`          | bearer token for hosted endpoints; read from the environment only, never logged |
| `EVALGATE_CONFIG`, `EVALGATE_PRICING`, `EVALGATE_PROFILES` | config, pricing and comma-separated profile overlays for the API |
| `EVALGATE_CORPUS`, `EVALGATE_AUTO_INGEST=0`                 | corpus directory, and skipping ingest at API startup |

Real embeddings (downloads a ~90 MB model on first use):

```bash
pip install -e '.[local-ml]'
EVALGATE_EMBEDDING_PROVIDER=sentence-transformers evalgate-local ingest
```

Generation with Ollama (`ollama pull llama3.2` first) or any OpenAI-compatible server such as
vLLM, LM Studio or llama.cpp:

```bash
EVALGATE_GENERATION_PROVIDER=ollama EVALGATE_LLM_MODEL=llama3.2 make local
EVALGATE_GENERATION_PROVIDER=openai-compatible EVALGATE_LLM_BASE_URL=http://localhost:8000/v1 \
  EVALGATE_LLM_MODEL=my-model make local
```

In Docker, reach a server on the host with
`EVALGATE_LLM_BASE_URL=http://host.docker.internal:11434/v1`, and build the image with
sentence-transformers via `EVALGATE_EXTRAS=local,local-ml,demo docker compose up --build`.

## Evaluating local mode

```bash
evalgate run --mode local                                # in-process, FAISS + configured providers
evalgate run --api-url http://127.0.0.1:8080 --no-sign   # over HTTP against the running API
```

With the default offline providers, local mode produces the same metrics as `--mode mock`, so
it passes the gate against `eval/baseline.json`. That baseline is calibrated for the offline
providers: with real models the numbers move (for example, all-MiniLM-L6-v2 embeddings score
recall@k 0.964 on the golden set and trip the regression rule while still clearing the absolute
floor). Keep a separate baseline for such a setup, the same way `eval/baseline.live.json`
exists for Bedrock:

```bash
EVALGATE_EMBEDDING_PROVIDER=sentence-transformers \
  evalgate run --mode local --update-baseline --baseline eval/baseline.local-ml.json
```

## Streamlit demo

`demo/app.py` talks to the local API when one is running on `EVALGATE_API_URL` (default
`http://localhost:8080`), otherwise it runs the pipeline in-process; set
`EVALGATE_AWS_API_URL` (and `AWS_REGION`) to query a deployed stack with SigV4 signing using
your normal AWS credential chain. The sidebar sets `top_k`, and in in-process mode the
generation model used for cost estimates and an eval profile overlay. The **Report** tab reads
`reports/report.json` (`EVALGATE_REPORT`) and can run a mock eval for any profile.
