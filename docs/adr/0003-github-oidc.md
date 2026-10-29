# ADR 0003: Keyless CI/CD with GitHub OIDC and split plan/apply roles

- Status: Accepted
- Date: 2026-10-28

## Context

CI needs to read infrastructure state for plans, invoke Bedrock for live evals, and apply
changes on merge. Long-lived access keys in repository secrets are a common source of
credential leaks and are hard to rotate. Pull requests must never be able to change
infrastructure.

## Decision

- Authenticate GitHub Actions to AWS with the GitHub OIDC identity provider
  (`token.actions.githubusercontent.com`, audience `sts.amazonaws.com`).
- **Plan role**: trusted for `pull_request` events and the `main` branch of this repository
  only; `ReadOnlyAccess`, read access to state, write access limited to `*.tflock` lock
  objects, and optional `bedrock:InvokeModel` for the live eval.
- **Apply role**: trusted only for the `dev` and `prod` GitHub environments, so environment
  protection rules (required reviewers, branch restrictions) apply to every deploy. It has
  `PowerUserAccess` plus IAM actions restricted to `evalgate-*` roles and policies, and an
  explicit deny on modifying the CI roles themselves.
- Create both roles and the state bucket in a separate `infra/bootstrap` root with local state,
  applied once by an administrator.
- Jobs that need AWS are skipped when the repository variables are not set, so forks and new
  clones stay green.

## Consequences

- Positive: no static AWS credentials exist anywhere; sessions are short-lived and scoped to
  repository, event and environment.
- Positive: a compromised PR workflow can read but not change the account.
- Negative: `PowerUserAccess` is broad for a deploy role; teams should replace it with a
  service-scoped policy once the resource set is stable (tracked in `docs/extending.md`).
- Negative: fork PRs do not get plan or live-eval results (no OIDC token for forks), only
  the offline gate.
