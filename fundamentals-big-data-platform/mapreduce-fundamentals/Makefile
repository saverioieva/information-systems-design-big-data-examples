COMPOSE = docker compose
up:
	$(COMPOSE) up -d --build --wait api mongo-express
	$(COMPOSE) build tools
seed map shuffle reduce wordcount compare-combiner:
	$(COMPOSE) run --rm tools python -m app.demo $@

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

.PHONY: up seed map shuffle reduce wordcount compare-combiner status logs down reset test

.PHONY: smoke
smoke: seed
	$(COMPOSE) run --rm tools python -m app.demo smoke

# Classroom demonstration (non-destructive except for the three named samples).
.PHONY: demo
demo:
	$(MAKE) up
	$(COMPOSE) run --rm tools python -m app.demo demo

# Compute-only experiments: no database or API dependency.
WORKERS ?= 4
WORKER_COUNTS ?= 2,4
DOCUMENTS ?= 256
WORDS ?= 50000
REPEATS ?= 3
SEED ?= 42
COMBINER ?= --combiner

.PHONY: demo-sequential demo-parallel benchmark build-tools
demo-sequential demo-parallel benchmark: build-tools
build-tools:
	$(COMPOSE) build tools

demo-sequential:
	$(COMPOSE) run --rm --no-deps tools python -m app.local demo --workers 1
demo-parallel:
	$(COMPOSE) run --rm --no-deps tools python -m app.local demo --workers $(WORKERS)
benchmark:
	$(COMPOSE) run --rm --no-deps tools python -m app.local benchmark --documents $(DOCUMENTS) --words $(WORDS) --workers $(WORKER_COUNTS) --repeats $(REPEATS) --seed $(SEED) $(COMBINER)
