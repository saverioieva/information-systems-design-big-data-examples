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
