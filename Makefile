# QuickQ developer + ops shortcuts.  `make help`
SHELL := /bin/bash
PROJECT_ID ?= quickq-519015
REGION     ?= asia-south1
ZONE       ?= asia-south1-a
SHA        := $(shell git rev-parse --short HEAD 2>/dev/null || echo dev)

.DEFAULT_GOAL := help
.PHONY: help env up down logs ps backend-install lint format test migrate frontend-install frontend-dev \
        frontend-build docker-build docker-run infra-setup infra-github-vars api-url ready api-logs \
        worker-ssh worker-logs

help: ## Show this help
	@awk 'BEGIN{FS=":.*##"} /^[a-zA-Z_-]+:.*##/{printf "  %-18s %s\n",$$1,$$2}' $(MAKEFILE_LIST)

env: ## Create .env from .env.example (won't overwrite)
	@test -f .env && echo ".env exists" || cp .env.example .env

# ---- local dev --------------------------------------------------------------
up: ## Start local stack (postgres, redis, api, worker, frontend)
	docker compose up -d --build
down: ## Stop local stack (keeps volumes)
	docker compose down
logs: ## Tail local logs
	docker compose logs -f --tail=100
ps: ## Local container status
	docker compose ps

backend-install: ## uv sync backend (CPU torch)
	cd backend && uv sync
lint: ## Ruff lint backend
	cd backend && uv run ruff check .
format: ## Ruff fix + format backend
	cd backend && uv run ruff check --fix . && uv run ruff format .
test: ## Backend tests
	cd backend && uv run pytest -q
migrate: ## Alembic upgrade head (uses DATABASE_URL)
	cd backend && uv run alembic upgrade head

frontend-install: ## npm ci frontend
	cd frontend && npm ci
frontend-dev: ## Vite dev server
	cd frontend && npm run dev
frontend-build: ## Production build of the frontend
	cd frontend && npm run build

docker-build: ## Build the production backend image locally
	docker build --build-arg GIT_SHA=$(SHA) --build-context demo_kb=eval/datasets/quickq_kb -t quickq-api:$(SHA) -t quickq-api:local ./backend
docker-run: ## Run the local production image against .env (host network)
	docker run --rm --env-file .env --network host quickq-api:local

# ---- cloud ops --------------------------------------------------------------
infra-setup: ## Provision/reconcile all GCP resources (idempotent)
	./infra/setup.sh
infra-github-vars: ## Re-set GitHub Actions repo variables
	./infra/setup.sh github
api-url: ## Print the Cloud Run API URL
	@gcloud run services describe quickq-api --region $(REGION) --project $(PROJECT_ID) --format 'value(status.url)'
ready: ## Hit /ready on the deployed API
	@curl -fsS "$$(gcloud run services describe quickq-api --region $(REGION) --project $(PROJECT_ID) --format 'value(status.url)')/ready"; echo
api-logs: ## Recent Cloud Run logs
	gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="quickq-api"' --project $(PROJECT_ID) --limit 50
worker-ssh: ## SSH to the worker VM through IAP
	gcloud compute ssh quickq-worker --zone $(ZONE) --project $(PROJECT_ID) --tunnel-through-iap
worker-logs: ## Tail worker container logs over IAP
	gcloud compute ssh quickq-worker --zone $(ZONE) --project $(PROJECT_ID) --tunnel-through-iap --command 'cd /opt/quickq && sudo docker compose logs --tail=100 worker'
