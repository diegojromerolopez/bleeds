.PHONY: check lint test test-unit test-integration build run e2e e2e-local test-redis-official clean all

BLOOD ?= blood
PORT ?= 6379
APP_DIR := apps/bleeds
BIN := bin/bleeds

all: check lint test build

check:
	$(BLOOD) check

lint:
	$(BLOOD) lint --dead --entry bleeds.main

test:
	$(BLOOD) test

test-unit:
	$(BLOOD) test \
		$(APP_DIR)/domain/domain_tests.blood \
		$(APP_DIR)/repositories/keyspace_tests.blood \
		$(APP_DIR)/repositories/collections_tests.blood \
		$(APP_DIR)/repositories/journal_tests.blood \
		$(APP_DIR)/services/commands_tests.blood \
		$(APP_DIR)/infrastructure/resp_tests.blood

test-integration:
	$(BLOOD) test $(APP_DIR)/infrastructure/integration_tests.blood

build:
	@mkdir -p bin
	$(BLOOD) build bleeds.main -o $(BIN)

run: build
	PORT=$(PORT) ./$(BIN)

e2e-local: build
	python3 -m unittest discover -s tests/e2e -p "test_*.py" -v

e2e:
	docker compose -f docker-compose.e2e.yml up --build --abort-on-container-exit --exit-code-from test-runner-e2e
	docker compose -f docker-compose.e2e.yml down --volumes --remove-orphans

test-redis-official: build
	./tests/e2e/run_redis_tcl_tests.sh

clean:
	rm -rf bin
