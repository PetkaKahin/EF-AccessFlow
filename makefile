STAGE ?= dev

ifeq ($(STAGE),dev)
ENV_FILE ?= .env
else ifeq ($(STAGE),prod)
ENV_FILE ?= docker/.env.prod
else ifeq ($(STAGE),test)
ENV_FILE ?= docker/.env.test
else
$(error STAGE must be dev, test or prod)
endif

COMPOSE := ACCESSFLOW_STAGE="$(STAGE)" docker compose --env-file "$(ENV_FILE)"

.DEFAULT_GOAL := help
.PHONY: help env init config up ps logs start stop restart down smoke mock-response mock-requests \
	erpnext-backup erpnext-migrate erpnext-clear-cache erpnext-doctor erpnext-enable-scheduler activepieces-backup \
	test-up test-down test-reset test-delivery test-access test-demo-delivery test-telegram-recovery telegram-check telegram-webhook

TAIL ?= 100

up ps logs start stop restart: export ACCESSFLOW_COMPOSE_SERVICES := $(value SERVICE)
logs: export ACCESSFLOW_LOG_TAIL := $(value TAIL)
logs: export ACCESSFLOW_LOG_FOLLOW := $(value FOLLOW)

help:
	@printf '%s\n' 'make init          Create local settings and start the stack' \
		'make config        Validate the Compose model' \
		'make smoke         Check HTTP endpoints of the running stack' \
		'make up            Build and apply settings (optionally SERVICE=activepieces)' \
		'make ps / logs     Inspect services (optionally SERVICE=activepieces, logs accept FOLLOW=1 TAIL=100)' \
		'make start / stop / restart  Control running services (optionally SERVICE=mockserver)' \
		'make down          Stop the stack and preserve volumes' \
		'make mock-response SERVICE=GitLab STATUS=200  Set a demo response in Mock Server' \
		'make mock-requests REQUEST=AR-00010  Show recorded demo requests and HTTP responses' \
		'make erpnext-backup / erpnext-migrate / erpnext-clear-cache  Maintain the ERPNext site' \
		'make erpnext-doctor / erpnext-enable-scheduler  Inspect or enable the ERPNext scheduler' \
		'make activepieces-backup > activepieces.dump  Export the Activepieces database' \
		'make test-up / test-down  Start or stop the isolated test stack' \
		'make STAGE=test test-reset  Remove the isolated test stack and its volumes' \
		'make STAGE=test test-access          Run Frappe tests (optional MODULE)' \
		'make STAGE=test test-telegram-recovery  Verify retry without waiting for the timer' \
		'make STAGE=test test-demo-delivery   Run the configured delivery demo' \
		'make STAGE=test test-delivery        Run the configured Activepieces delivery checks' \
		'make telegram-check Verify the configured Telegram route without changing the webhook' \
		'make telegram-webhook Register the configured Telegram webhook' \
		'STAGE=prod         Select production configuration'

env:
	@sh docker/scripts/create-env.sh "$(ENV_FILE)"

init: up

config: env
	$(COMPOSE) config --quiet

up: env
	set -f; $(COMPOSE) up --build --detach --wait --wait-timeout 600 -- $$ACCESSFLOW_COMPOSE_SERVICES

ps:
	set -f; $(COMPOSE) ps -a -- $$ACCESSFLOW_COMPOSE_SERVICES

logs:
	@set -f; \
		follow=; if [ "$$ACCESSFLOW_LOG_FOLLOW" = 1 ]; then follow=--follow; fi; \
		$(COMPOSE) logs --tail "$$ACCESSFLOW_LOG_TAIL" $$follow -- $$ACCESSFLOW_COMPOSE_SERVICES

start stop restart:
	set -f; $(COMPOSE) $@ -- $$ACCESSFLOW_COMPOSE_SERVICES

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

mock-requests: export ACCESSFLOW_MOCK_REQUEST := $(value REQUEST)
mock-requests:
	@$(COMPOSE) exec -T activepieces node --input-type=module - "$$ACCESSFLOW_MOCK_REQUEST" < docker/scripts/show-mock-requests.mjs

erpnext-backup:
	$(COMPOSE) exec -T erpnext-backend sh -c 'bench --site "$$ERPNEXT_SITE" backup --with-files'

erpnext-migrate:
	$(COMPOSE) exec -T erpnext-backend sh -c 'bench --site "$$ERPNEXT_SITE" migrate'

erpnext-clear-cache:
	$(COMPOSE) exec -T erpnext-backend sh -c 'bench --site "$$ERPNEXT_SITE" clear-cache'

erpnext-doctor:
	$(COMPOSE) exec -T erpnext-backend sh -c 'bench --site "$$ERPNEXT_SITE" doctor'

erpnext-enable-scheduler:
	$(COMPOSE) exec -T erpnext-backend sh -c 'bench --site "$$ERPNEXT_SITE" enable-scheduler && bench --site "$$ERPNEXT_SITE" clear-cache'

activepieces-backup:
	@$(COMPOSE) exec -T activepieces-db sh -c 'pg_dump -U "$$POSTGRES_USER" -Fc "$$POSTGRES_DB"'

smoke:
	@set -eu; \
		erpnext=$$($(COMPOSE) port erpnext-frontend 8080); \
		activepieces=$$($(COMPOSE) port activepieces 80); \
		curl -fsS --max-time 10 "http://$$erpnext/api/method/ping" | grep -q pong; \
		curl -fsS --max-time 10 "http://$$activepieces/api/v1/health" >/dev/null; \
		$(COMPOSE) exec -T mockserver /mockserver-healthcheck; \
		printf '%s\n' 'ERPNext, Activepieces and Mock Server responded.'

test-up:
	$(MAKE) STAGE=test ENV_FILE=docker/.env.test up
	$(MAKE) STAGE=test ENV_FILE=docker/.env.test erpnext-migrate
	$(MAKE) STAGE=test ENV_FILE=docker/.env.test erpnext-enable-scheduler

test-down:
	$(MAKE) STAGE=test ENV_FILE=docker/.env.test down

test-reset:
	@test "$(STAGE)" = test || { printf '%s\n' 'Use make STAGE=test test-reset.' >&2; exit 2; }
	$(COMPOSE) down --volumes

test-delivery: export ACCESSFLOW_TEST_FLOW_ID := $(value FLOW_ID)
test-delivery:
	@test "$(STAGE)" = test || { printf '%s\n' 'Use make STAGE=test test-delivery.' >&2; exit 2; }
	@set -eu; \
		case "$$ACCESSFLOW_TEST_FLOW_ID" in ''|*[!a-zA-Z0-9_-]*) \
			printf '%s\n' 'Set FLOW_ID to the published flow in the test stack.' >&2; exit 2;; esac; \
		mockserver=$$($(COMPOSE) port mockserver 1080); \
		activepieces=$$($(COMPOSE) port activepieces 80); \
		export ACCESSFLOW_MOCK_SERVER_URL="http://$$mockserver"; \
		export ACCESSFLOW_DELIVERY_URL="http://$$activepieces/api/v1/webhooks/$$ACCESSFLOW_TEST_FLOW_ID/sync"; \
		python3 -B tests/activepieces/test_delivery.py -v

test-access: export ACCESSFLOW_TEST_MODULE := $(value MODULE)
test-access:
	@test "$(STAGE)" = test || { printf '%s\n' 'Use make STAGE=test test-access.' >&2; exit 2; }
	@$(COMPOSE) exec -T erpnext-backend sh -c '\
		if [ -n "$$1" ]; then set -- --module "$$1"; else set -- --app access_flow; fi; \
		bench --site "$$ERPNEXT_SITE" run-tests "$$@"' sh "$$ACCESSFLOW_TEST_MODULE"

test-demo-delivery:
	@test "$(STAGE)" = test || { printf '%s\n' 'Use make STAGE=test test-demo-delivery.' >&2; exit 2; }
	$(COMPOSE) exec -T erpnext-backend sh -c 'bench_dir=$$PWD; cd sites && "$$bench_dir/env/bin/python" -m access_flow.tests.demo_acceptance -v'

test-telegram-recovery:
	@test "$(STAGE)" = test || { printf '%s\n' 'Use make STAGE=test test-telegram-recovery.' >&2; exit 2; }
	$(COMPOSE) exec -T erpnext-backend sh -c 'bench --site "$$ERPNEXT_SITE" run-tests --module access_flow.tests.test_telegram --test test_notification_recovers_after_activepieces_is_back'
