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
