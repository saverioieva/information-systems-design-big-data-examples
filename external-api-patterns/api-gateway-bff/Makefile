.PHONY: up ps demo demo-failure logs down test clean
up:
	docker compose up --build -d
ps:
	docker compose ps
demo:
	python3 scripts/demo.py
demo-failure:
	@bash -c 'trap "docker compose start kitchen >/dev/null" EXIT; docker compose stop kitchen >/dev/null; python3 scripts/demo.py --failure'
logs:
	docker compose logs --tail=80
test:
	python3 -m unittest discover -s tests -v
down:
	docker compose down
clean:
	docker compose down --remove-orphans
