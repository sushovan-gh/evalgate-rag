# The eval gate

The gate answers one question for every pull request: **is this change at least as good, and
not meaningfully more expensive, than what is already on the target branch?**

## Inputs

| File | Role |
|---|---|
| `config/pipeline.yaml` | Pipeline under test (the same file Terraform deploys) |
| `config/pricing.yaml` | Model and infrastructure unit prices for cost estimation |
| `eval/corpus/*.md` | Documents indexed for the run |
| `eval/golden.jsonl` | One JSON object per line: `id`, `question`, `relevant_sources`, `reference_answer` |
| `eval/thresholds.yaml` | Absolute limits and allowed regressions |
| `eval/baseline.json` | Accepted metrics of the target branch |
| `eval/profiles/*.yaml` | Optional overrides merged into the pipeline (`--profile`, repeatable) |

## Metrics

| Metric | Definition |
|---|---|
| `recall_at_k` | Share of relevant source documents found in the top *k* (chunks de-duplicated by source) |
| `mrr` | Mean reciprocal rank of the first relevant source |
| `faithfulness` | Share of answer sentences whose content terms are mostly (>= 60%) present in the retrieved context; an explicit refusal counts as faithful |
| `answer_relevance` | Coverage of the reference answer's key terms by the generated answer |
| `cost_per_query_usd` | Mean of embedding + generation tokens x `pricing.yaml` + per-request infrastructure overhead |
| `latency_p95_ms`, token means | Reported, not gated by default |

Answer metrics are lexical and deterministic, so the offline gate never flakes. In live mode,
`--judge` replaces faithfulness and relevance with an LLM judge (any Bedrock chat model via the
Converse API, 1-5 scores normalised to 0-1).

Sources are compared by file name, so a deployed key such as `docs/rotation.md` matches the
golden label `rotation.md`.

## Modes

| Mode | Embeddings | Index | Generation | Needs AWS |
|---|---|---|---|---|
| `mock` (default) | Deterministic feature hashing of stemmed terms | In-memory cosine | Extractive: best-supported context sentences with citations; token counts estimated | No |
| `live` | Bedrock Titan V2 | In-memory over the eval corpus | Bedrock Converse | Yes (OIDC) |
| `--api-url` | Deployed stack | Deployed vector store | Deployed stack | Yes (SigV4) |

The mock embedder is not a substitute for a real model. It does respond to the settings that
usually regress in practice (chunk size and overlap, `top_k`, title prefixing, embedding
dimensions, model choice for cost), which is what a merge gate needs.

## Rules

```yaml
absolute:            # must always hold
  recall_at_k:        {min: 0.90}
  cost_per_query_usd: {max: 0.00015}
regression:          # relative to the target branch's baseline
  max_drop:          {recall_at_k: 0.03, mrr: 0.05, faithfulness: 0.05, answer_relevance: 0.05}
  max_increase_pct:  {cost_per_query_usd: 15}
```

A run fails if **any** rule fails. `evalgate run` exits `1` on failure, `0` on success and
`2` on usage errors, and writes `report.md` (also the job summary and PR comment) and
`report.json` (machine-readable, uploaded as an artifact).

## Why the baseline comes from the target branch

In CI the workflow fetches `eval/baseline.json` from the PR's base branch instead of using the
copy in the PR. A PR that lowers the baseline therefore cannot pass on the strength of its own
edit. To accept a trade-off on purpose (for example, a cheaper model with slightly lower
relevance), relax `thresholds.yaml` or the baseline in a PR of its own, where reviewers and
CODEOWNERS see the change explicitly. Absolute thresholds still apply in every case.

## Updating the baseline

```bash
make eval-baseline     # runs the gate and rewrites eval/baseline.json only if the run passes
```

## Making it a required check

In **Settings → Branches → Branch protection rules** (or a ruleset) for `main`, require the
status check `Offline eval` (from the *Eval gate* workflow) and the CI jobs. `deploy.yml` also runs the eval itself
before `plan` and `apply`, so a direct push cannot skip it.

## Example: two "bad" PRs

| Profile | Change | Result |
|---|---|---|
| `degraded-retrieval.yaml` | 12-word chunks, no overlap, `top_k: 1` | recall 0.43, MRR 0.43, relevance 0.18 → **fail** |
| `expensive-model.yaml` | Nova Pro, `top_k: 8` | quality unchanged, cost +1,654% → **fail** |
