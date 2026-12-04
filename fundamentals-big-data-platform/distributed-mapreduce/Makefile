COMPOSE = docker compose
COUNT ?= 40
WORKERS ?= 4
DELAY ?= 0.1
up:
	$(COMPOSE) up -d --build --scale mapper=2 --scale reducer=2 --wait
	$(COMPOSE) build tools
seed:
	$(COMPOSE) run --rm tools python -m app.demo seed $(COUNT)
run-job:
	$(COMPOSE) run --rm tools python -m app.demo run $(COUNT) $(DELAY)
job-status:
	$(COMPOSE) run --rm tools python -m app.demo status
scale-mappers:
	$(COMPOSE) up -d --scale mapper=$(WORKERS) mapper
demo-worker-failure:
	$(COMPOSE) run --rm tools python -m app.demo submit 40 1
	$(COMPOSE) stop -t 0 mapper
	$(COMPOSE) up -d --scale mapper=2 mapper
	$(COMPOSE) run --rm tools python -m app.demo wait
demo-data-skew:
	$(COMPOSE) run --rm tools python -m app.demo skew $(COUNT) 0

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

.PHONY: up seed run-job job-status scale-mappers demo-worker-failure demo-data-skew status logs down reset test

# Compare the same small workload on two and four mapper containers.
DEMO_COUNT ?= 12
DEMO_DELAY ?= 0.4
.PHONY: demo
demo:
	$(MAKE) up
	@echo "=== 1. Two mapper containers ==="
	$(COMPOSE) run --rm tools python -m app.demo quick $(DEMO_COUNT) $(DEMO_DELAY)
	$(MAKE) scale-mappers WORKERS=4
	@echo "=== 2. Four mapper containers ==="
	$(COMPOSE) run --rm tools python -m app.demo quick $(DEMO_COUNT) $(DEMO_DELAY)
