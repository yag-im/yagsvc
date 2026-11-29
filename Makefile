.DEFAULT_GOAL := help
SHELL := /bin/bash
UV ?= uv

APP_NAME := yagsvc
DOCKER_IMAGE_TAG := $(APP_NAME):local
HOST_PORT ?= 8090

# the uv installer puts uv/uvx into ~/.local/bin
export PATH := $(HOME)/.local/bin:$(PATH)

.PHONY: help bootstrap format lint typecheck precommit test test-integration build docker-build docker-run run audit clean

help: ## Show this help message
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-18s\033[0m %s\n", $$1, $$2}'

bootstrap: ## Create the virtualenv, install dependencies and git hooks
	$(UV) lock
	$(UV) sync
	$(UV) run pre-commit install --install-hooks

format: ## Auto-format and auto-fix the codebase
	$(UV) run ruff format .
	$(UV) run ruff check --fix .

lint: ## Run linters and formatting checks
	$(UV) run ruff check .
	$(UV) run ruff format --check .

typecheck: ## Run static type checking
	$(UV) run pyright

precommit: ## Run every pre-commit hook against all files
	$(UV) run pre-commit run --all-files

test: ## Run the unit test suite
	$(UV) run pytest tests/unit

test-integration: ## Run the integration test suite (requires sqldb, see .env/secrets.env)
	$(UV) run pytest tests/integration

build: ## Build the wheel and sdist
	rm -rf dist
	$(UV) build

docker-build: ## Build the container image
	docker build \
		--build-arg APP_VERSION=$$($(UV) run python -c "from yagsvc import __version__; print(__version__)") \
		--build-arg GIT_SHA=$$(git rev-parse --short HEAD 2>/dev/null || echo unknown) \
		--build-arg BUILD_TIMESTAMP=$$(date -u +%Y-%m-%dT%H:%M:%SZ) \
		--tag $(DOCKER_IMAGE_TAG) .

docker-run: ## Run the container image locally (reads .env and secrets.env)
	docker run --rm -it \
		--name yag-$(APP_NAME) \
		-p $(HOST_PORT):8080/tcp \
		--add-host sqldb.yag.dc:host-gateway \
		--add-host host.docker.internal:host-gateway \
		--env-file .env \
		--env-file secrets.env \
		$(DOCKER_IMAGE_TAG)

run: ## Run the service locally
	$(UV) run yagsvc

audit: ## Audit locked dependencies for known vulnerabilities
	$(UV) export --frozen --no-dev --no-emit-project --format requirements-txt | \
		$(UV) run pip-audit --no-deps --requirement /dev/stdin

clean: ## Remove build artefacts and caches
	rm -rf dist build .pytest_cache .ruff_cache .coverage htmlcov
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
