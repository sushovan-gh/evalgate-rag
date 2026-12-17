# Experiments: does an eval gate catch what ordinary CI misses?

All numbers in this file come from the scripts in `experiments/` and the raw results in
`experiments/results/`. To rebuild every table and figure from the raw results, run:

    python -m experiments.report      # same as python -m experiments.analyze

To rerun the experiments from scratch, run `make experiments` (this needs the `experiments` extra and a local Ollama).
The generated tables are in `experiments/results/tables.md`. The sections below copy them and add context.

## Setup

- **Hardware**: 8 vCPU Intel Xeon (x86-64), 15 GB RAM, no GPU, Debian 13.
- **Software**: Python 3.12.14, torch 2.16.0+cpu, sentence-transformers 6.3.0, transformers 5.27.1,
  faiss-cpu 1.16.1, numpy 2.5.5, Ollama 0.40.23 (default 4096-token context), Terraform 1.13.4.
- **Embedders** (Hugging Face revisions are pinned in the run JSON):
  - hashing-512 (the repository's mock embedder)
  - sentence-transformers/all-MiniLM-L6-v2
  - sentence-transformers/paraphrase-MiniLM-L3-v2
  - BAAI/bge-small-en-v1.5
- **Generators**:
  - The extractive reference generator (it ignores the prompt).
  - Ollama qwen2.5:0.5b (a8b0c5157701), qwen2.5:1.5b (65ec06548149) and llama3.2:3b (a80c4f17acd5).
- **Judge**: Ollama qwen2.5:3b (357c53fb659c) through `OpenAICompatibleJudge` (used in the Phase 1/3 LLM comparison table). It rates 1-5, and the rating is mapped to 0-1. The phase-2 `llm-golden` track ran without an LLM judge (`judge_model: null`) and gated on the pipeline's lexical metrics plus cost.
- **Seeds**:
  - Dataset sampling uses seed 13; the SQuAD-100 subset uses seed 1.
  - The bootstrap uses seed 0 with 2000 resamples.
  - LLM decoding uses temperature 0.
- **Cost**: these are *estimates*, not measured bills. Token counts are priced with `config/pricing.yaml`
  (Amazon Titan Embeddings v2 plus Nova Lite list prices).
  - Local models are priced at an assumed tier:
    - qwen2.5:0.5b at the Nova Micro tier.
    - qwen2.5:1.5b, qwen2.5:3b and llama3.2:3b at the Nova Lite tier.
  - No cloud service was called.

## Datasets

| name | source | license | size used | notes |
|---|---|---|---|---|
| golden | this repository (`eval/`) | repository license | 28 questions, 8 docs | the set that CI gates on |
| squad-300 | SQuAD v1.1 dev (Rajpurkar et al., 2016) | CC BY-SA 4.0 | 300 questions over 10 articles (390 paragraphs) | squad-300-100 is a seed-1 subset of 100 |
| scifact | BEIR SciFact test split (Wadden et al., 2020; Thakur et al., 2021) | CC BY-NC 2.0 | 300 queries, 5183 docs | retrieval only |

The datasets are downloaded into `.local/experiments/data`, where pinned SHA-256 hashes verify them. They are not redistributed in this repository.

## Phase 2: injected regressions, benign changes, repeats

- **Catalog**: `experiments/injections.py` holds 19 regressions, 9 benign changes and 3 runs of the unchanged repository.
- **Checks recorded for each change**:
  - Ordinary CI: ruff check, ruff format, the unit tests, terraform fmt and terraform validate.
  - The mock eval gate, as it runs in CI.
  - The eval gate on the `st` track (MiniLM-L6 with extractive answers) for golden and squad-300.
  - The eval gate on the `llm-golden` track (MiniLM-L6 with Ollama qwen2.5:1.5b, lexical metrics) for golden.
  - A significance-aware gate: it fails a change when the paired-bootstrap 95% CI of a quality delta is entirely below zero, or when cost rises more than 15%.
- **Datasets**:
  - golden uses `eval/thresholds.yaml`.
  - squad uses `experiments/configs/thresholds-squad.yaml`, which has only the regression rules.
- **Baseline**: the unchanged repository measured with the same track.
- **The "pytest including the eval-harness tests" row** is listed on its own. Three repository tests run the eval and compare against the committed baseline snapshot, so they fail on *any* metric change, including benign ones.

| change | kind | ruff_check | ruff_format | pytest_unit | terraform_fmt | terraform_validate | any ordinary CI | pytest incl. eval tests | mock gate | llm-golden | st-golden | st-squad |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| base-r1 | unchanged | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass |
| base-r2 | unchanged | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass |
| base-r3 | unchanged | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass |
| chunk-size-128 | benign | pass | pass | pass | pass | pass | pass | FAIL | pass | pass | pass | pass |
| chunk-size-40 | regression | pass | pass | pass | pass | pass | pass | FAIL | FAIL | pass | pass | pass |
| chunk-size-400 | regression | pass | pass | pass | pass | pass | pass | FAIL | FAIL | FAIL | FAIL | pass |
| chunker-drops-tail | regression | pass | pass | FAIL | pass | pass | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL |
| citations-stripped | regression | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass |
| config-comment | benign | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass |
| docs-changelog | benign | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass |
| docs-readme | benign | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass |
| embed-dims-256 | regression | pass | pass | pass | pass | pass | pass | FAIL | pass | pass | pass | pass |
| max-tokens-24 | regression | pass | pass | pass | pass | pass | pass | FAIL | FAIL | FAIL | FAIL | FAIL |
| min-score-0.5 | regression | pass | pass | FAIL | pass | pass | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL |
| no-overlap | regression | pass | pass | pass | pass | pass | pass | FAIL | pass | pass | pass | pass |
| no-title-header | regression | pass | pass | pass | pass | pass | pass | FAIL | pass | pass | pass | pass |
| overlap-25 | benign | pass | pass | pass | pass | pass | pass | FAIL | pass | pass | pass | pass |
| pricier-llm | regression | pass | pass | pass | pass | pass | pass | FAIL | FAIL | FAIL | FAIL | FAIL |
| pricing-new-entry | benign | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass |
| prompt-first-passage-only | regression | pass | pass | FAIL | pass | pass | FAIL | FAIL | pass | FAIL | pass | pass |
| query-truncation | regression | pass | pass | pass | pass | pass | pass | FAIL | FAIL | FAIL | FAIL | FAIL |
| rank-inversion | regression | pass | pass | FAIL | pass | pass | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL |
| refactor-retrieve | benign | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass |
| smaller-llm | regression | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass |
| tokenizer-no-lowercase | regression | pass | pass | FAIL | pass | pass | FAIL | FAIL | FAIL | pass | pass | pass |
| top-k-1 | regression | pass | pass | pass | pass | pass | pass | FAIL | FAIL | FAIL | FAIL | FAIL |
| top-k-12 | regression | pass | pass | pass | pass | pass | pass | FAIL | FAIL | FAIL | FAIL | FAIL |
| top-k-5 | benign | pass | pass | pass | pass | pass | pass | FAIL | pass | pass | pass | pass |
| truncated-prompt | regression | pass | pass | pass | pass | pass | pass | FAIL | pass | pass | pass | pass |
| vector-store-memory | benign | pass | pass | FAIL | pass | pass | FAIL | FAIL | pass | pass | pass | pass |
| weaker-embedder | regression | pass | pass | pass | pass | pass | pass | pass | pass | FAIL | FAIL | FAIL |

| check | regressions caught | benign changes flagged (false positives) | unchanged repeats flagged |
|---|---|---|---|
| ordinary CI (any) | 5/19 | 1/9 | 0/2 |
| pytest including the eval-harness tests | 16/19 | 4/9 | 0/2 |
| eval gate, mock (as in CI) | 11/19 | 0/9 | 0/2 |
| eval gate, llm-golden | 11/19 | 0/9 | 0/2 |
| eval gate, st-golden | 10/19 | 0/9 | 0/2 |
| eval gate, st-squad | 9/19 | 0/9 | 0/2 |
| significance-aware gate, llm-golden | 9/19 | 0/9 | 0/2 |
| significance-aware gate, st-golden | 9/19 | 0/9 | 0/2 |
| significance-aware gate, st-squad | 11/19 | 1/9 | 0/2 |
| any eval gate configuration | 13/19 | 0/9 | 0/2 |

Measured label (st-squad paired bootstrap): chunk-size-128, chunker-drops-tail, max-tokens-24, min-score-0.5, no-overlap, pricier-llm, query-truncation, rank-inversion, tokenizer-no-lowercase, top-k-1, top-k-12, weaker-embedder

| check | measured regressions caught | measured non-regressions flagged |
|---|---|---|
| ordinary CI (any) | 4/12 | 2/16 |
| pytest including the eval-harness tests | 11/12 | 9/16 |
| eval gate, mock (as in CI) | 9/12 | 2/16 |
| eval gate, llm-golden | 9/12 | 2/16 |
| eval gate, st-golden | 9/12 | 1/16 |
| eval gate, st-squad | 9/12 | 0/16 |
| significance-aware gate, llm-golden | 7/12 | 2/16 |
| significance-aware gate, st-golden | 8/12 | 1/16 |

**How to read these tables:**
- Ordinary CI catches only the regressions that break a unit-tested invariant (5/19), and flags 1/9 benign changes (`vector-store-memory`, which trips a unit test pinning the default value).
- The eval gates together catch **13/19** with **0/9** false positives on the benign changes and **0/2** on unchanged repeats.
- The `llm-golden` track alone catches **11/19** with **0/9** false positives (9/19 under the significance-aware gate). Crucially, it catches `prompt-first-passage-only` (`answer_relevance` drops from 0.8134 to 0.7355, breaching both the absolute floor and the 0.05 regression limit; `faithfulness` drops from 0.9643 to 0.9286), which every extractive track misses because the extractive generator ignores the prompt.
- Six regressions are still missed by every eval gate, for reasons the experiment design explains:
  - `citations-stripped`: the lexical metrics strip citations before scoring.
  - `smaller-llm` (qwen2.5:0.5b) and `truncated-prompt`: on `llm-golden` both lower `answer_relevance` (0.8134 to 0.7870 and 0.7966), but the drops (-0.026 and -0.017) are smaller than the 0.05 regression limit.
  - `embed-dims-256`, `no-title-header` and `no-overlap`: the effect is real (`no-overlap` is statistically significant on squad: recall -0.020, MRR -0.030) but smaller than the configured `max_drop`.

## Noise

| run | metric | n | mean | 95% CI | noise band (1.96 SE) | repeat runs | range across repeats |
|---|---|---|---|---|---|---|---|
| llm-golden | recall_at_k | 28 | 0.9643 | [0.8929, 1.0000] | 0.068 | 3 | 0 |
| llm-golden | mrr | 28 | 0.9107 | [0.8214, 0.9821] | 0.086 | 3 | 0 |
| llm-golden | faithfulness | 28 | 0.9643 | [0.8929, 1.0000] | 0.068 | 3 | 0 |
| llm-golden | answer_relevance | 28 | 0.8134 | [0.7034, 0.9113] | 0.103 | 3 | 0.015 |
| llm-golden | cost_per_query_usd | 28 | 5.825e-05 | [5.652e-05, 6.011e-05] | 1.84e-06 | 3 | 1.2e-07 |
| st-golden | recall_at_k | 28 | 0.9643 | [0.8929, 1.0000] | 0.068 | 3 | 0 |
| st-golden | mrr | 28 | 0.9107 | [0.8214, 0.9821] | 0.086 | 3 | 0 |
| st-golden | faithfulness | 28 | 1.0000 | [1.0000, 1.0000] | 0 | 3 | 0 |
| st-golden | answer_relevance | 28 | 0.8819 | [0.7620, 0.9732] | 0.108 | 3 | 0 |
| st-golden | cost_per_query_usd | 28 | 7.051e-05 | [6.869e-05, 7.215e-05] | 1.71e-06 | 3 | 0 |
| st-squad | recall_at_k | 300 | 0.9000 | [0.8633, 0.9333] | 0.034 | 3 | 0 |
| st-squad | mrr | 300 | 0.7872 | [0.7486, 0.8256] | 0.039 | 3 | 0 |
| st-squad | faithfulness | 300 | 1.0000 | [1.0000, 1.0000] | 0 | 3 | 0 |
| st-squad | answer_relevance | 300 | 0.8128 | [0.7673, 0.8556] | 0.044 | 3 | 0 |
| st-squad | cost_per_query_usd | 300 | 7.664e-05 | [7.549e-05, 7.776e-05] | 1.15e-06 | 3 | 0 |

Every track except `llm-golden` is deterministic, so repeat runs have zero range. Even on `llm-golden` at temperature 0, `answer_relevance` has a small non-zero range across 3 unchanged repeats (**0.015**, from 0.8040 to 0.8193) and `cost_per_query_usd` varies by 1.2e-07; neither comes close to the regression limits (0/2 repeats flagged). The *sampling* noise is much larger:
- On golden (n=28), the 1.96·SE band (recall 0.068, MRR 0.086, answer relevance 0.103–0.108) is larger than the configured `max_drop` (0.03 and 0.05).
- On squad-300 (n=300), it is about the same as `max_drop` (recall 0.034, MRR 0.039, answer relevance 0.044).
- So on a 28-question golden set, a threshold-only gate cannot tell a 0.03–0.05 drop from sampling noise. Larger eval sets or paired tests are needed.

## Phase 1 and Phase 3: quality, estimated cost, latency

| dataset | embedder | chunk | top-k | recall@k | MRR | cost/query (USD) | p50 latency ms |
|---|---|---|---|---|---|---|---|
| golden | paraphrase-MiniLM-L3-v2 | 60 | 1 | 0.875 | 0.893 | 3.5e-05 | 3.0 |
| golden | all-MiniLM-L6-v2 | 60 | 1 | 0.946 | 0.964 | 3.59e-05 | 4.3 |
| golden | bge-small-en-v1.5 | 60 | 1 | 0.982 | 1.000 | 3.59e-05 | 7.1 |
| scifact | hashing-512 | 60 | 1 | 0.322 | 0.333 | 4.28e-05 | 3.0 |
| scifact | all-MiniLM-L6-v2 | 60 | 1 | 0.511 | 0.527 | 4.37e-05 | 27.9 |
| scifact | bge-small-en-v1.5 | 60 | 1 | 0.582 | 0.607 | 4.56e-05 | 28.4 |
| scifact | bge-small-en-v1.5 | 120 | 1 | 0.594 | 0.623 | 5.29e-05 | 29.9 |
| scifact | bge-small-en-v1.5 | 60 | 2 | 0.644 | 0.637 | 5.33e-05 | 21.4 |
| scifact | bge-small-en-v1.5 | 120 | 2 | 0.634 | 0.640 | 6.55e-05 | 32.7 |
| scifact | bge-small-en-v1.5 | 60 | 4 | 0.693 | 0.656 | 6.93e-05 | 17.6 |
| scifact | bge-small-en-v1.5 | 120 | 4 | 0.705 | 0.667 | 9.13e-05 | 19.9 |
| scifact | bge-small-en-v1.5 | 60 | 8 | 0.765 | 0.676 | 0.0001 | 17.3 |
| scifact | bge-small-en-v1.5 | 120 | 8 | 0.771 | 0.681 | 0.000143 | 17.3 |
| squad-300 | hashing-512 | 60 | 1 | 0.600 | 0.600 | 3.96e-05 | 39.6 |
| squad-300 | all-MiniLM-L6-v2 | 60 | 1 | 0.737 | 0.737 | 4.02e-05 | 4.4 |
| squad-300 | bge-small-en-v1.5 | 60 | 1 | 0.817 | 0.817 | 4.07e-05 | 10.7 |
| squad-300 | bge-small-en-v1.5 | 60 | 2 | 0.890 | 0.853 | 4.86e-05 | 7.5 |
| squad-300 | bge-small-en-v1.5 | 60 | 4 | 0.943 | 0.872 | 6.09e-05 | 10.1 |
| squad-300 | bge-small-en-v1.5 | 60 | 8 | 0.973 | 0.877 | 8.26e-05 | 13.0 |

### Phase 1 default configuration (chunk 120, top-k 4, extractive)

| dataset | embedder | recall_at_k | mrr | faithfulness | answer_relevance | cost_per_query_usd | p50_latency_ms | ingest_s |
|---|---|---|---|---|---|---|---|---|
| golden | hashing-512 | 1.000 | 0.917 | 1.000 | 0.887 | 7.2e-05 | 1.000 | 0 |
| golden | paraphrase-MiniLM-L3-v2 | 0.893 | 0.839 | 1.000 | 0.818 | 6.94e-05 | 3.270 | 0.010 |
| golden | all-MiniLM-L6-v2 | 0.964 | 0.911 | 1.000 | 0.882 | 7.05e-05 | 4.790 | 0.010 |
| golden | bge-small-en-v1.5 | 0.964 | 0.929 | 1.000 | 0.858 | 7.11e-05 | 7.130 | 0.010 |
| squad-300 | hashing-512 | 0.730 | 0.642 | 1.000 | 0.696 | 7.68e-05 | 20.750 | 0.100 |
| squad-300 | paraphrase-MiniLM-L3-v2 | 0.853 | 0.714 | 1.000 | 0.779 | 7.76e-05 | 3.310 | 0.250 |
| squad-300 | all-MiniLM-L6-v2 | 0.900 | 0.787 | 1.000 | 0.813 | 7.66e-05 | 4.720 | 0.220 |
| squad-300 | bge-small-en-v1.5 | 0.927 | 0.825 | 1.000 | 0.841 | 7.85e-05 | 7.390 | 0.230 |
| scifact | hashing-512 | 0.424 | 0.359 | n/a | n/a | 8.5e-05 | 0.920 | 3.100 |
| scifact | paraphrase-MiniLM-L3-v2 | 0.549 | 0.495 | n/a | n/a | 8.91e-05 | 21.170 | 8.510 |
| scifact | all-MiniLM-L6-v2 | 0.677 | 0.602 | n/a | n/a | 8.83e-05 | 13.640 | 6.550 |
| scifact | bge-small-en-v1.5 | 0.705 | 0.667 | n/a | n/a | 9.13e-05 | 19.950 | 8.020 |

### Phase 1/3 local LLMs (all-MiniLM-L6-v2 retriever, judge qwen2.5:3b)

| dataset | generator | recall_at_k | mrr | faithfulness | answer_relevance | judge_faithfulness | judge_answer_relevance | judge_errors | cost_per_query_usd | avg_output_tokens | p50_latency_ms | p95_latency_ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| golden | qwen2.5:0.5b | 0.964 | 0.911 | 0.946 | 0.771 | 0.778 | 0.815 | 1.000 | 4.14e-05 | 22.000 | 1086.400 | 1843.300 |
| golden | qwen2.5:1.5b | 0.964 | 0.911 | 0.964 | 0.819 | 0.796 | 0.861 | 1.000 | 5.81e-05 | 19.800 | 1586.480 | 2350.000 |
| golden | llama3.2:3b | 0.964 | 0.911 | 1.000 | 0.542 | 0.472 | 0.537 | 1.000 | 5.7e-05 | 15.000 | 3122.360 | 5849.400 |
| golden | extractive | 0.964 | 0.911 | 1.000 | 0.882 | 0.667 | 0.768 | 1.000 | 7.05e-05 | 43.300 | 4.680 | 6.700 |
| squad-300-100 | qwen2.5:0.5b | 0.880 | 0.781 | 0.938 | 0.601 | 0.729 | 0.742 | 4.000 | 4.35e-05 | 39.200 | 1381.960 | 2889.500 |
| squad-300-100 | qwen2.5:1.5b | 0.880 | 0.781 | 0.970 | 0.769 | 0.763 | 0.763 | 4.000 | 5.92e-05 | 26.200 | 1958.480 | 3745.500 |
| squad-300-100 | llama3.2:3b | 0.880 | 0.781 | 0.960 | 0.589 | 0.588 | 0.505 | 3.000 | 5.89e-05 | 26.200 | 4539.130 | 11964.800 |
| squad-300-100 | extractive | 0.880 | 0.781 | 1.000 | 0.767 | 0.742 | 0.666 | 2.000 | 7.64e-05 | 79.500 | 6.390 | 11.800 |

### Gate wall-clock runtime (golden set, CLI)

| mode | runs | mean s | min s | max s |
|---|---|---|---|---|
| mock | 3 | 0.1 | 0.1 | 0.1 |
| local-st-extractive | 3 | 6.0 | 5.7 | 6.3 |
| local-st-ollama-qwen2.5-1.5b | 3 | 47.1 | 40.6 | 59.0 |

Notes:
- **Pareto frontier**: the table at the start of this section lists the points on the MRR-vs-cost frontier across all three datasets (golden, squad-300 and scifact). The full grid (4 embedders × 3 chunk sizes × 4 top-k values × 3 datasets = 144 runs) is in `results/phase3/grid.csv`.
- **SciFact retrieval grid**: on the 5183-document BEIR SciFact test split (retrieval only), default-configuration (chunk 120, top-k 4) recall@4 / MRR ranks embedders identically to SQuAD-300: `bge-small-en-v1.5` (0.705 / 0.667) > `all-MiniLM-L6-v2` (0.677 / 0.602) > `paraphrase-MiniLM-L3-v2` (0.549 / 0.495) > `hashing-512` (0.424 / 0.359). Across the full SciFact grid, the highest MRR is `bge-small-en-v1.5` at chunk 120, top-k 8 (MRR 0.681, recall@8 0.771, estimated cost 1.43e-04 USD/query, p50 17.3 ms) and the highest recall@k is `bge-small-en-v1.5` at chunk 240, top-k 8 (recall@8 0.821, MRR 0.680, estimated cost 2.06e-04 USD/query, p50 18.5 ms).
- **Hashing on golden**: the hashing embedder scores higher than the neural embedders on the tiny golden set (recall 1.000), but is far worse on both SQuAD-300 (0.730) and SciFact (0.424), showing that a tiny in-domain set can rank embedders wrongly.
- **Local LLMs and judged extractive reference**:
  - On golden, `qwen2.5:1.5b` reaches lexical relevance 0.819 and judged relevance 0.861; `llama3.2:3b` often answers with a bare citation such as "[1]", which lexical faithfulness scores 1.000 while relevance (0.542) and the judge (faithfulness 0.472, relevance 0.537) penalize it.
  - On `squad-300-100`, `llama3.2:3b` shows the same pattern (lexical faithfulness 0.960, lexical relevance 0.589, judge faithfulness 0.588, judge relevance 0.505, p50 4539 ms, p95 11965 ms, 3 judge errors). The judged `extractive` reference scores lexical faithfulness 1.000 and lexical relevance 0.767, but the judge rates `qwen2.5:1.5b` higher on both faithfulness (0.763 vs 0.742) and relevance (0.763 vs 0.666) at lower estimated cost (5.92e-05 vs 7.64e-05 USD/query, because extractive outputs average 79.5 tokens vs 26.2).
- **Latency**: p50 latency is the per-query retrieval plus generation time in this process. It is not network latency.
- **Gate runtime**: the mock gate takes about 0.1 s. A local gate with real embeddings and extractive answers takes about 6 s. A local gate with a 1.5B LLM on CPU takes 41–59 s (mean 47.1 s).

Figures (each in `experiments/figures/` as both .png and .pdf):
- `detection_matrix`: which checks catch each change.
- `noise_vs_threshold`
- `pareto_quality_cost`
- `llm_quality_cost`

## Limitations

- **Small golden set**: 28 questions give wide confidence intervals (see Noise). SQuAD-300 is larger, but it is single-hop and extractive; SciFact is retrieval-only.
- **Lexical metrics**:
  - Faithfulness and relevance are term-overlap heuristics.
  - They are blind to citation removal.
  - They give full faithfulness to answers with no content sentences.
- **Judge limits**:
  - The judge is a 3B local model (`qwen2.5:3b`). It has not been calibrated against human labels.
  - Malformed judge outputs are counted in `judge_errors` and excluded from the judge averages.
  - Judge and two of the generators come from the same model family (Qwen), which can bias the judge.
  - The phase-2 `llm-golden` track ran without an LLM judge (lexical gate metrics only).
- **Ordinary CI scope**: "ordinary CI" here means ruff, ruff format, unit tests, terraform fmt and terraform validate. The repository's tflint, checkov and actionlint jobs were not run; they do not inspect pipeline behaviour.
- **Synthetic regressions**: the injected regressions were written by the author, and real regressions may be distributed differently. Ground-truth labels are the intended labels, plus a measured label (`st-squad` paired bootstrap) reported separately.
- **Cost model**: cost is an estimate from list prices and an assumed price tier for local models.
- **Hardware**: everything runs on CPU. LLM latency would be very different on a GPU or a hosted API.
