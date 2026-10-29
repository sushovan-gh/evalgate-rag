# Developer shortcuts. Every target works offline without AWS credentials.

PYTHON ?= python3
TF_DIRS := infra/bootstrap infra/envs/dev infra/envs/prod $(wildcard infra/modules/*)

.PHONY: help install lint fmt test eval eval-degraded eval-baseline tf-validate tflint checkov actionlint clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-16s %s\n", $$1, $$2}'

install: ## Install the package with development dependencies
	$(PYTHON) -m pip install -e '.[dev]'

fmt: ## Format Python and Terraform
	ruff format .
	ruff check --fix .
	terraform fmt -recursive infra

test: ## Run unit tests
	pytest

eval: ## Run the offline eval gate (same as CI)
	evalgate run --mode mock --out reports

eval-degraded: ## Demonstrate a failing gate with a degraded retrieval profile
	-evalgate run --mode mock --profile eval/profiles/degraded-retrieval.yaml --out reports/degraded

eval-baseline: ## Regenerate eval/baseline.json from the current configuration
	evalgate run --mode mock --update-baseline --out reports

tf-validate: ## terraform fmt -check plus init/validate for every module and root
	terraform fmt -check -recursive infra
	@for d in $(TF_DIRS); do \
		echo "==> $$d"; \
		terraform -chdir=$$d init -backend=false -input=false >/dev/null && terraform -chdir=$$d validate || exit 1; \
	done

tflint: ## Lint Terraform
	tflint --init --config $(CURDIR)/infra/.tflint.hcl
	cd infra && tflint --recursive --config $(CURDIR)/infra/.tflint.hcl

checkov: ## Static security scan of Terraform
	checkov --config-file .checkov.yaml

actionlint: ## Lint GitHub Actions workflows
	actionlint

lint: ## All static checks
	ruff check .
	ruff format --check .
	$(MAKE) tf-validate tflint checkov actionlint

clean: ## Remove build artifacts and caches
	find . -type d \( -name .terraform -o -name __pycache__ -o -name .pytest_cache -o -name .ruff_cache -o -name '*.egg-info' -o -name .build \) -prune -exec rm -rf {} +
	rm -rf reports reports-*
