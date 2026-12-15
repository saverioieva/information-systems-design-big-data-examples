COMPOSE = docker compose
TOOLS = $(COMPOSE) run --rm --no-deps tools python -m app.main
COUNT ?= 100
DEMO_COUNT ?= 6
OLAP_COUNT ?= 20000
REPEATS ?= 5

.PHONY: up generate ingest list-raw inspect-raw etl rebuild quality-report query-warehouse query-dimensions query-marts analysis compare layout benchmark ch-client status logs down reset test smoke demo
up:
	$(COMPOSE) up -d --wait seaweedfs postgres clickhouse adminer
	$(MAKE) refresh-views
	$(COMPOSE) build tools
	$(TOOLS) ready

# Refresh ordinary view definitions on both fresh and existing warehouse volumes.
# This does not rebuild or truncate the physical tables.
.PHONY: refresh-views star-access-compare star-access-explain
refresh-views:
	$(COMPOSE) exec -T postgres psql -v ON_ERROR_STOP=1 --single-transaction -U lab -d analytics < sql/views.sql
	$(COMPOSE) exec -T clickhouse clickhouse-client --user lab --password lab --multiquery < sql/views.sql

star-access-compare star-access-explain:
	$(TOOLS) $@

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
	$(COMPOSE) --profile bi down
reset:
	$(COMPOSE) --profile bi down -v --remove-orphans
test:
	$(COMPOSE) run --build --rm --no-deps tools python -m unittest discover -s tests -v

smoke:
	$(MAKE) generate COUNT=100
	$(MAKE) ingest
	$(MAKE) etl
	$(TOOLS) smoke
	$(MAKE) olap-compare
	$(MAKE) star-access-compare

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

# Native OLAP on both warehouses (no Superset needed).
OLAP_TARGETS = olap-slice olap-dice olap-rollup olap-drilldown olap-cube olap-pivot olap-compare
.PHONY: $(OLAP_TARGETS) olap-prepare superset-up superset-down superset-logs superset-smoke
# Replaces the raw object and both warehouse snapshots with a richer dataset.
olap-prepare:
	$(TOOLS) generate $(OLAP_COUNT) --profile olap
	$(MAKE) ingest
	$(MAKE) etl
	$(TOOLS) verify $(OLAP_COUNT)

$(OLAP_TARGETS):
	$(TOOLS) $@

# Optional BI layer, using the existing PostgreSQL warehouse and a separate metadata DB.
superset-up:
	$(MAKE) up
	$(COMPOSE) exec -T postgres psql -v ON_ERROR_STOP=1 -U lab -d analytics < superset/warehouse-reader.sql
	$(COMPOSE) --profile bi up -d --wait superset-meta
	$(COMPOSE) --profile bi run --rm --no-deps --entrypoint /bin/bash superset /lab-bi/init.sh
	$(COMPOSE) --profile bi up -d --wait superset
	@echo 'Open http://localhost:8089/superset/dashboard/ftgo-analytics/ and http://localhost:8089/superset/dashboard/ftgo-business-reporting/ (admin / admin)'

superset-smoke:
	$(COMPOSE) --profile bi exec -T superset python /lab-bi/smoke.py

superset-logs:
	$(COMPOSE) --profile bi logs --tail=100 superset superset-meta

superset-down:
	$(COMPOSE) --profile bi stop superset superset-meta
