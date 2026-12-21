.PHONY: lint test up down demo bronze k8s-render tf-fmt

PYTHON ?= python

lint:
	ruff check .

test:
	$(PYTHON) -m pytest --ignore=tests/test_api_live_integration.py --ignore=tests/test_warehouse.py --ignore=tests/e2e -q

up:
	docker compose up --build -d --wait

demo:
	$(PYTHON) docker/make_demo_seed.py
	DEMO_DATA=1 docker compose up --build -d --wait

down:
	docker compose down

bronze:
	$(PYTHON) src/export_bronze_parquet.py

k8s-render:
	kubectl kustomize k8s/

tf-fmt:
	terraform -chdir=infra/terraform fmt -check -recursive
