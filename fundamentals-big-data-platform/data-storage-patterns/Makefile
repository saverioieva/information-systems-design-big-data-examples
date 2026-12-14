COMPOSE = docker compose
TOOLS = $(COMPOSE) run --rm --no-deps tools python -m app.main
COUNT ?= 100
DEMO_COUNT ?= 6
REPEATS ?= 5

.PHONY: up generate ingest list-raw inspect-raw etl rebuild quality-report query-warehouse query-dimensions query-marts analysis compare layout benchmark ch-client status logs down reset test smoke demo
up:
	$(COMPOSE) up -d --wait seaweedfs postgres clickhouse adminer
	$(COMPOSE) build tools
	$(TOOLS) ready

generate:
	$(TOOLS) generate $(COUNT)

ingest list-raw inspect-raw etl rebuild quality-report query-warehouse query-dimensions query-marts analysis compare layout:
	$(TOOLS) $@

benchmark:
	$(TOOLS) benchmark $(REPEATS)

ch-client:
	$(COMPOSE) exec clickhouse clickhouse-client --user lab --password lab

status:
	$(COMPOSE) ps
logs:
	$(COMPOSE) logs --tail=100
down:
	$(COMPOSE) down
reset:
	$(COMPOSE) down -v --remove-orphans
test:
	$(COMPOSE) run --build --rm --no-deps tools python -m unittest discover -s tests -v

smoke:
	$(MAKE) generate COUNT=100
	$(MAKE) ingest
	$(MAKE) etl
	$(TOOLS) smoke

demo:
	$(MAKE) up
	$(MAKE) generate COUNT=$(DEMO_COUNT)
	$(MAKE) ingest
	@echo "=== 1. Data Lake: raw S3 objects ==="
	$(MAKE) list-raw
	$(MAKE) inspect-raw
	@echo "=== 2. Data Warehouses: common star schema ==="
	$(MAKE) etl
	$(MAKE) query-dimensions
	$(MAKE) query-warehouse
	@echo "=== 3. Data Marts: sales and delivery views ==="
	$(MAKE) query-marts
	$(MAKE) analysis
	$(TOOLS) verify $(DEMO_COUNT)
