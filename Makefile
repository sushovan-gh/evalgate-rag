# Developer shortcuts. Every target works offline without AWS credentials.

PYTHON ?= python3
HOST ?= 127.0.0.1
PORT ?= 8080
DEMO_PORT ?= 8503
TF_DIRS := infra/bootstrap infra/envs/dev infra/envs/prod $(wildcard infra/modules/*)

.PHONY: help install install-local lint fmt test eval eval-degraded eval-baseline local local-ingest local-eval demo \
	docker-up tf-validate tflint checkov actionlint clean experiments experiments-analyze

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-16s %s\n", $$1, $$2}'

install: ## Install the package with development dependencies
	$(PYTHON) -m pip install -e '.[dev]'

install-local: ## Install with local mode (FAISS, FastAPI) and Streamlit demo extras
	$(PYTHON) -m pip install -e '.[dev,local,demo]'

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

local-ingest: ## Ingest eval/corpus into the local FAISS index (.local/index)
	evalgate-local ingest

local: local-ingest ## Ingest, then serve the local query API on http://127.0.0.1:8080 (no AWS)
	evalgate-local serve --host $(HOST) --port $(PORT) --no-ingest

local-eval: ## Run the eval gate against local mode (FAISS + configured local providers)
	evalgate run --mode local --out reports/local

demo: ## Streamlit demo on http://localhost:8503 (uses the local API, else in-process)
	streamlit run demo/app.py --server.headless=true --server.port=$(DEMO_PORT) --browser.gatherUsageStats=false

docker-up: ## Build and start the API and demo containers
	docker compose up --build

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

experiments: ## Paper experiments, phases 1-3 (hours on CPU; needs '.[experiments]' and Ollama, see experiments/RESULTS.md)
	$(PYTHON) -m experiments.datasets
	$(PYTHON) -m experiments.phase2 --tracks st:golden,st:squad --repeats 3
	$(PYTHON) -m experiments.phase2 --tracks llm:golden --skip-ci --repeats 3 --work-suffix=-llm
	$(PYTHON) -m experiments.sweep llm
	$(PYTHON) -m experiments.sweep grid
	$(PYTHON) -m experiments.sweep runtime --repeats 3
	$(PYTHON) -m experiments.analyze

experiments-analyze: ## Rebuild experiment tables and figures from the committed raw results
	$(PYTHON) -m experiments.analyze

clean: ## Remove build artifacts and caches
	find . -type d \( -name .terraform -o -name __pycache__ -o -name .pytest_cache -o -name .ruff_cache -o -name '*.egg-info' -o -name .build \) -prune -exec rm -rf {} +
	rm -rf reports reports-* .local
