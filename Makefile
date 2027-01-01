.PHONY: test lint compose-up compose-down smoke scenario-healthy scenario-failing helm-lint helm-template validate
PYTHON ?= python
HELM ?= helm
COMPOSE ?= docker compose

test:
	$(PYTHON) -m pytest -q

lint:
	ruff check . --exclude .venv

compose-up:
	$(COMPOSE) up -d --build

compose-down:
	$(COMPOSE) down

smoke:
	curl --fail --silent --show-error http://localhost:8000/health

scenario-healthy:
	SCENARIO=healthy $(COMPOSE) --profile tools run --rm -e SCENARIO=healthy worker

scenario-failing:
	SCENARIO=failing $(COMPOSE) --profile tools run --rm -e SCENARIO=failing worker

helm-lint:
	$(HELM) lint charts/releasepilot

helm-template:
	$(HELM) template releasepilot charts/releasepilot --namespace releasepilot

validate:
	bash scripts/validate.sh

