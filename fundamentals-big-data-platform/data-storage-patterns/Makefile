COMPOSE = docker compose
COUNT ?= 100
up:
	$(COMPOSE) up -d --wait postgres adminer
	$(COMPOSE) build tools
generate:
	$(COMPOSE) run --rm tools python -m app.main generate $(COUNT)
ingest inspect-raw etl quality-report query-warehouse query-marts rebuild:
	$(COMPOSE) run --rm tools python -m app.main $@

.PHONY: status logs down reset test
status:
	$(COMPOSE) ps
logs:
	$(COMPOSE) logs --tail=100
down:
	$(COMPOSE) down
reset:
	$(COMPOSE) down -v --remove-orphans
test:
	$(COMPOSE) run --rm --no-deps tools python -m unittest discover -s tests -v

.PHONY: up generate ingest inspect-raw etl quality-report query-warehouse query-marts rebuild status logs down reset test

.PHONY: smoke
smoke:
	$(MAKE) generate COUNT=100
	$(MAKE) ingest
	$(MAKE) etl
	$(COMPOSE) run --rm tools python -m app.main smoke

# Small snapshot for the classroom; replaces the previous demo snapshot.
DEMO_COUNT ?= 6
.PHONY: demo
demo:
	$(MAKE) up
	$(MAKE) generate COUNT=$(DEMO_COUNT)
	$(MAKE) ingest
	@echo "=== 1. Data Lake: raw source records ==="
	$(MAKE) inspect-raw
	@echo "=== 2. Data Warehouse: curated order facts ==="
	$(MAKE) etl
	$(MAKE) query-warehouse
	@echo "=== 3. Data Marts: sales and delivery views ==="
	$(MAKE) query-marts
	$(COMPOSE) run --rm tools python -m app.main verify $(DEMO_COUNT)
