## What does this change?

<!-- A short description of the change and why it is needed. -->

## Type of change

- [ ] Retrieval / generation behaviour (`config/pipeline.yaml`, `src/evalgate_rag/`)
- [ ] Infrastructure (`infra/`)
- [ ] Eval harness, golden set or thresholds (`src/evalgate/`, `eval/`)
- [ ] CI/CD, docs or tooling

## Eval gate

The **Eval gate** check posts its report as a comment on this pull request.

- [ ] The eval gate passes, or the regression is intentional and explained below.
- [ ] If quality or cost moved on purpose, `eval/baseline.json` was regenerated with `make eval-baseline`.
- [ ] Threshold changes (`eval/thresholds.yaml`) are justified below.

## Infrastructure

- [ ] `terraform fmt`, `validate`, `tflint` and `checkov` pass (`make lint`).
- [ ] The Terraform plan for dev/prod was reviewed (when AWS is configured).
- [ ] New resources are tagged and their cost is noted in `docs/cost.md` when significant.

## Notes for reviewers

<!-- Anything that needs extra attention, follow-ups, screenshots. -->
