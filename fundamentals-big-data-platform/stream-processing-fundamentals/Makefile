COMPOSE = docker compose
RUN ?= demo
up:
	$(COMPOSE) up -d --build kafka kafka-ui postgres api processor
	$(COMPOSE) build tools
produce:
	$(COMPOSE) run --rm tools python -m app.demo produce $(RUN)
inspect:
	$(COMPOSE) run --rm tools python -m app.demo inspect $(RUN)
replay:
	$(COMPOSE) run --rm tools python -m app.demo produce $(RUN)
restart-processor:
	$(COMPOSE) restart processor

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

.PHONY: up produce inspect replay restart-processor status logs down reset test

.PHONY: smoke
smoke:
	$(COMPOSE) run --rm tools python -m app.demo smoke-fresh

# Fresh run ID on each invocation; publish and inspect two waves.
.PHONY: demo
demo:
	$(MAKE) up
	$(COMPOSE) run --rm tools python -m app.demo demo
