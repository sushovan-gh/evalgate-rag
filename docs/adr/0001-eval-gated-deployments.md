# ADR 0001: Gate merges and deploys on retrieval quality and cost

- Status: Accepted
- Date: 2026-10-28

## Context

Changes to a RAG system (chunking, `top_k`, models, prompts) rarely break builds or tests but
often degrade answer quality or raise unit cost. Conventional IaC pipelines check syntax,
policy and plan diffs; none of those detect a behavioural regression. Reviewers cannot judge
the effect of `chunk_size: 400 -> 120` by reading a diff.

## Decision

- Keep all runtime behaviour in one file, `config/pipeline.yaml`, consumed by both Terraform
  (as Lambda environment) and the eval harness, so the evaluated and deployed configuration
  cannot drift.
- Run an eval on every pull request against a versioned golden set and gate on absolute
  thresholds **and** regression limits against the target branch's baseline.
- Treat **cost per query** as a gated metric alongside recall@k, MRR, faithfulness and answer
  relevance.
- Provide a deterministic offline mode so the gate works without cloud credentials, plus an
  optional live mode against Bedrock and against the deployed API.
- Run the same gate inside the deploy workflow before `terraform plan`/`apply`.

## Consequences

- Positive: regressions are caught before merge, with a numeric report in the PR; trade-offs
  are explicit because changing a threshold or baseline is a reviewed diff.
- Positive: the gate is cheap and fast (seconds, no network) and never flakes.
- Negative: offline lexical metrics approximate, but do not equal, semantic quality; the
  live job and the optional LLM judge cover that gap when AWS is configured.
- Negative: the golden set must be maintained as the corpus evolves.

## Alternatives considered

- *Manual evaluation before releases*: slow, inconsistent and skipped under time pressure.
- *Post-deploy monitoring only*: detects regressions after users see them.
- *LLM-judge only*: non-deterministic, needs credentials, unsuitable as a required check on forks.
