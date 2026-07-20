SHELL := /bin/sh
COMPOSE := docker compose
PROD_COMPOSE := docker compose -f compose.yaml -f compose.prod.yaml

.PHONY: up down rebuild logs backend-shell frontend-shell worker-shell migrate seed reindex reindex-runbooks reindex-incidents reindex-evidence demo-reset demo-verify deploy-check provision-demo remote-demo-reset verify-demo-deployment build-prod smoke-prod test lint format typecheck clean config

up:
	$(COMPOSE) up --build -d

down:
	$(COMPOSE) down --remove-orphans

rebuild:
	$(COMPOSE) build --no-cache
	$(COMPOSE) up -d

logs:
	$(COMPOSE) logs -f --tail=200

backend-shell:
	$(COMPOSE) exec api /bin/sh

frontend-shell:
	$(COMPOSE) exec frontend /bin/sh

worker-shell:
	$(COMPOSE) exec worker /bin/sh

migrate:
	$(COMPOSE) run --rm migrate

seed:
	$(COMPOSE) run --rm api python -m signalops.interfaces.seed

reindex:
	$(COMPOSE) run --rm api python -m signalops.interfaces.reindex all

reindex-runbooks:
	$(COMPOSE) run --rm api python -m signalops.interfaces.reindex runbook

reindex-incidents:
	$(COMPOSE) run --rm api python -m signalops.interfaces.reindex incident

reindex-evidence:
	$(COMPOSE) run --rm api python -m signalops.interfaces.reindex evidence

demo-reset:
	@./scripts/demo-reset.sh

demo-verify:
	$(COMPOSE) run --rm api python -m signalops.interfaces.demo_verify

deploy-check:
	$(COMPOSE) run --rm --no-deps api python -m signalops.interfaces.deploy_check

provision-demo:
	$(COMPOSE) run --rm migrate
	$(COMPOSE) run --rm api python -m signalops.interfaces.seed
	$(COMPOSE) run --rm api python -m signalops.interfaces.reindex all
	$(COMPOSE) run --rm api python -m signalops.interfaces.worker_drain
	$(COMPOSE) run --rm api python -m signalops.interfaces.demo_verify

remote-demo-reset:
	$(COMPOSE) run --rm api python -m signalops.interfaces.remote_demo_reset

verify-demo-deployment:
	$(COMPOSE) run --rm --no-deps api python -m signalops.interfaces.verify_demo_deployment

build-prod:
	$(PROD_COMPOSE) build

smoke-prod:
	@./scripts/smoke-prod.sh

test:
	$(COMPOSE) run --rm --no-deps api pytest --cov=signalops --cov-report=term-missing
	$(COMPOSE) run --rm --no-deps frontend npm test -- --run

lint:
	$(COMPOSE) run --rm --no-deps api ruff check src tests
	$(COMPOSE) run --rm --no-deps frontend npm run lint

format:
	$(COMPOSE) run --rm --no-deps api ruff format src tests
	$(COMPOSE) run --rm --no-deps frontend npm run format

typecheck:
	$(COMPOSE) run --rm --no-deps api mypy src
	$(COMPOSE) run --rm --no-deps frontend npm run typecheck

clean:
	$(COMPOSE) down --remove-orphans --volumes

config:
	$(COMPOSE) config --quiet
