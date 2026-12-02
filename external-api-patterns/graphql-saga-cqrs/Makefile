.PHONY: up down reset ps logs test demo-comparison demo-outage
up:
	docker compose up -d --build --wait strawberry-gateway ariadne-gateway kafka-ui adminer mongo-express

down:
	docker compose down

reset:
	docker compose down -v

ps:
	docker compose ps

logs:
	docker compose logs -f strawberry-gateway ariadne-gateway order accounting kitchen delivery orchestrator history

test:
	docker compose run --rm --build --no-deps strawberry-gateway python -m pytest -q tests

demo-comparison:
	docker compose run --rm --no-deps --build --entrypoint python demo -m scripts.compare --scenario compare

demo-outage:
	docker compose stop kitchen
	@echo 'Kitchen stopped. Run GraphQL queries from the README; restore with docker compose start kitchen.'

# Observe a completed Saga with a stale projection, then catch up using the same token.
.PHONY: demo-saga-consistency-token
demo-saga-consistency-token:
	@set -e; trap 'docker compose start stream-bridge delivery >/dev/null' EXIT; \
	 docker compose stop delivery; \
	 docker compose run --rm --no-deps --build --entrypoint python demo -m scripts.saga_consistency_token before-delivery; \
	 docker compose stop stream-bridge; \
	 docker compose start delivery; \
	 docker compose run --rm --no-deps --entrypoint python demo -m scripts.saga_consistency_token stale; \
	 docker compose start stream-bridge; \
	 docker compose run --rm --no-deps --entrypoint python demo -m scripts.saga_consistency_token ready
