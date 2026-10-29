# Security policy

## Reporting a vulnerability

Please **do not** open a public issue. Report vulnerabilities privately through
[GitHub security advisories](https://github.com/sushovan-gh/evalgate-rag/security/advisories/new).
Include steps to reproduce and the affected files or modules. You can expect an
acknowledgement within a few days.

## Supported versions

Security fixes are made on the `main` branch.

## Security design

- No long-lived cloud credentials: CI uses GitHub OIDC with separate plan (read-only) and
  apply (environment-bound) roles. See [ADR 0003](docs/adr/0003-github-oidc.md).
- The query API uses IAM (SigV4) authorization by default and stage throttling.
- Buckets block public access, enforce TLS, and are encrypted and versioned.
- Each Lambda function has its own role, scoped to specific bucket prefixes, the vector index
  and the Bedrock models in use.
- CI runs checkov and TFLint on all Terraform; intentional exceptions are listed with a
  justification in `.checkov.yaml`.

Deployers are responsible for the data they index; do not ingest secrets or personal data
without appropriate controls (see the hardening checklist in `docs/extending.md`).
