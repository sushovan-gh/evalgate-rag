# Generated tables (python -m experiments.analyze)

## Phase 2 detection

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

## Phase 3 Pareto frontier (MRR vs cost)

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

## Phase 1 default configuration (chunk 120, top-k 4, extractive)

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

## Phase 1/3 local LLMs (all-MiniLM-L6-v2 retriever, judge qwen2.5:3b)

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

## Gate wall-clock runtime (golden set, CLI)

| mode | runs | mean s | min s | max s |
|---|---|---|---|---|
| mock | 3 | 0.1 | 0.1 | 0.1 |
| local-st-extractive | 3 | 6.0 | 5.7 | 6.3 |
| local-st-ollama-qwen2.5-1.5b | 3 | 47.1 | 40.6 | 59.0 |

## Pending tracks

- none: every phase-2 track is complete and included above
