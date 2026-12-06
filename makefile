STAGE ?= dev

ifeq ($(STAGE),dev)
ENV_FILE ?= .env
else ifeq ($(STAGE),prod)
ENV_FILE ?= docker/.env.prod
else
$(error STAGE must be dev or prod)
endif

COMPOSE := ACCESSFLOW_STAGE="$(STAGE)" docker compose --env-file "$(ENV_FILE)"

.DEFAULT_GOAL := help
.PHONY: help env init config up ps logs down smoke mock-response test-delivery test-access test-demo-delivery telegram-check telegram-webhook

help:
	@printf '%s\n' 'make init          Create local settings and start the stack' \
		'make config        Validate the Compose model' \
		'make smoke         Check HTTP endpoints of the running stack' \
		'make ps / logs     Inspect services (optionally SERVICE=activepieces)' \
		'make down          Stop the stack and preserve volumes' \
		'make mock-response SERVICE=GitLab STATUS=200  Set a demo response in Mock Server' \
		'make test-delivery Run the Activepieces delivery tests (DEV)' \
		'make test-access   Run Frappe permissions, report and Telegram tests (DEV)' \
		'make test-demo-delivery Run the configured ERPNext → Activepieces → Mock Server demo (DEV)' \
		'make telegram-check Verify the configured Telegram route without changing the webhook' \
		'make telegram-webhook Register the configured Telegram webhook' \
		'STAGE=prod         Select production configuration'

env:
	@sh docker/scripts/create-env.sh "$(ENV_FILE)"

init: up

config: env
	$(COMPOSE) config --quiet

up: env
	$(COMPOSE) up --build --detach --wait --wait-timeout 600

ps:
	$(COMPOSE) ps -a

logs:
	$(COMPOSE) logs --tail 100 $(SERVICE)

down:
	$(COMPOSE) down

telegram-webhook:
	$(COMPOSE) run --rm --no-deps telegram-webhook

telegram-check:
	$(COMPOSE) run --rm --no-deps telegram-webhook --check

mock-response: export ACCESSFLOW_MOCK_SERVICE := $(value SERVICE)
mock-response: export ACCESSFLOW_MOCK_STATUS := $(value STATUS)
mock-response:
	@$(COMPOSE) exec -T activepieces node --input-type=module - "$$ACCESSFLOW_MOCK_SERVICE" "$$ACCESSFLOW_MOCK_STATUS" < docker/scripts/set-mock-response.mjs

smoke:
	@set -eu; \
		erpnext=$$($(COMPOSE) port erpnext-frontend 8080); \
		activepieces=$$($(COMPOSE) port activepieces 80); \
		curl -fsS --max-time 10 "http://$$erpnext/api/method/ping" | grep -q pong; \
		curl -fsS --max-time 10 "http://$$activepieces/api/v1/health" >/dev/null; \
		$(COMPOSE) exec -T mockserver /mockserver-healthcheck; \
		printf '%s\n' 'ERPNext, Activepieces and Mock Server responded.'

test-delivery:
	@set -eu; \
		if [ -z "$${ACCESSFLOW_MOCK_SERVER_URL:-}" ]; then \
			mockserver=$$($(COMPOSE) port mockserver 1080); \
			export ACCESSFLOW_MOCK_SERVER_URL="http://$$mockserver"; \
		fi; \
		python3 -B tests/activepieces/test_delivery.py -v

test-access:
	@test "$(STAGE)" = dev
	$(COMPOSE) exec -T erpnext-backend sh -c 'bench --site "$$ERPNEXT_SITE" run-tests --app access_flow'

test-demo-delivery:
	@test "$(STAGE)" = dev
	$(COMPOSE) exec -T erpnext-backend sh -c 'bench_dir=$$PWD; cd sites && "$$bench_dir/env/bin/python" -m access_flow.tests.demo_acceptance -v'
