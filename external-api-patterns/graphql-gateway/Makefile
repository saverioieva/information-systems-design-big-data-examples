.PHONY: up down logs demo test ps clean
up:
	docker compose up --build -d
ps:
	docker compose ps
logs:
	docker compose logs --tail=80
# The script validates both gateways with identical queries.
demo:
	python3 scripts/demo.py
test:
	python3 -m unittest discover -s tests -v
down:
	docker compose down
clean:
	docker compose down --remove-orphans
