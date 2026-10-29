# Cost model

Cost is a gated metric, not an afterthought. This page explains how it is estimated, what a
deployment costs, and which guard rails limit spend.

> Prices below are illustrative us-east-1 on-demand list prices at the time of writing. They
> change; check the AWS pricing pages and update `config/pricing.yaml`. The gate compares
> against a baseline computed with the same table, so relative changes stay meaningful even
> when absolute prices drift.

## Per-query estimate

`evalgate` and the query Lambda compute the same estimate:

```text
cost = embed_tokens  x embedding.input_per_1k  / 1000
     + input_tokens  x generation.input_per_1k  / 1000
     + output_tokens x generation.output_per_1k / 1000
     + sum(infrastructure_per_query_usd)          # API Gateway, Lambda requests/compute, vector query
```

With the committed configuration (Titan V2, Nova Lite, `top_k: 4`, 400 max output tokens), the
mock eval estimates about **$0.000072 per query, roughly $0.07 per 1,000 queries**. Swapping
in Nova Pro with `top_k: 8` raises that to about $0.0013 per query (+1,654%), which the gate
blocks.

Production traffic emits the same estimate as the `EstimatedCostUSD` EMF metric, so the
dashboard and the daily cost alarm use exactly the model the gate uses.

## Fixed (idle) cost

| Component | S3 Vectors backend (default) | OpenSearch Serverless backend |
|---|---|---|
| Vector store | Storage only (cents for this corpus) | OCU minimum, billed hourly even when idle: on the order of $175/month for the smallest dev/test footprint, about double with standby replicas |
| Lambda, API Gateway, SQS, SNS | $0 idle, pay per request | same |
| S3 documents bucket | Storage only | same |
| CloudWatch | 6 alarms, 5 custom metrics per service, 1 dashboard; often covered by the free tier, otherwise a few dollars per month | same |

S3 Vectors is the default for this reason (see [ADR 0002](adr/0002-s3-vectors-default.md)).

## Guard rails

| Guard rail | Where | Default |
|---|---|---|
| PR cost gate | `eval/thresholds.yaml` | absolute <= $0.00015 per query, <= +15% vs. baseline |
| API throttling | `rag-api` stage | burst 20, rate 10 req/s (dev) |
| Reserved concurrency | query / ingest functions | 10 / 5 |
| Max output tokens | `pipeline.yaml` | 400 |
| Daily estimated cost alarm | `observability` | $5 (dev) |
| AWS Budget (optional) | `observability`, `monthly_budget_usd` | off |
| Log retention | every log group | 30 days |

Worst case for the query path is bounded by throttling x max tokens x model price, so changing
any of those numbers is visible in review.
