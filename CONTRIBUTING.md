# Contributing

Thanks for your interest in improving evalgate-rag. Issues and pull requests are welcome.

## Development setup

```bash
python3 -m venv .venv && . .venv/bin/activate
make install            # package + dev tools (ruff, pytest)
pip install pre-commit && pre-commit install   # optional
```

Terraform work additionally needs Terraform >= 1.10, [TFLint](https://github.com/terraform-linters/tflint),
[checkov](https://www.checkov.io/) and [actionlint](https://github.com/rhysd/actionlint).

## Before opening a pull request

```bash
make test          # pytest
make eval          # offline eval gate; must pass
make lint          # ruff, terraform fmt/validate for every directory, tflint, checkov, actionlint
```

CI runs the same commands. A pull request is mergeable when CI and the **Eval gate** are green.

## Changing quality or cost on purpose

If a change intentionally moves a metric (for example a cheaper model with slightly lower
relevance):

1. Explain the trade-off in the PR description and paste the report table.
2. Relax `eval/thresholds.yaml` or refresh `eval/baseline.json` (`make eval-baseline`) in a
   **separate** pull request first. The gate always compares against the target branch's
   baseline, so the change is reviewed on its own.

## Conventions

- Python 3.11+, formatted and linted with ruff (`pyproject.toml`), type hints on public functions.
- Unit tests must not call the network or AWS; use the fakes in `tests/`.
- Terraform: one module per concern, `versions.tf`/`variables.tf`/`outputs.tf`/`main.tf`,
  every variable and output documented, `snake_case` names, no provider blocks in modules.
- Commit messages: imperative mood, e.g. `Add pgvector vector-store module`.
- Architectural decisions: add an ADR under `docs/adr/` using the existing format.

## Reporting bugs and requesting features

Use the issue templates. For security issues, follow [SECURITY.md](SECURITY.md) instead of
opening a public issue.

By contributing you agree that your contributions are licensed under the Apache License 2.0.
