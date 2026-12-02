.PHONY: up down logs demo demo-postgres demo-mongo demo-idempotency test test-integration test-integration-postgres test-integration-mongo inspect inspect-snapshots inspect-mongo idempotency-postgres idempotency-mongo idempotency-all reset
up:
	docker compose up -d --build --wait db mongo orders-es orders-es-mongo adminer mongo-express

down:
	docker compose down

logs:
	docker compose logs -f orders-es orders-es-mongo

demo: demo-postgres demo-mongo

demo-postgres:
	python3 scripts/demo.py --backend postgres

demo-mongo:
	python3 scripts/demo.py --backend mongo

demo-idempotency:
	python3 scripts/demo_idempotency.py --backend postgres
	python3 scripts/demo_idempotency.py --backend mongo

test:
	docker compose run --rm --build orders-es-tests

test-integration: test-integration-postgres test-integration-mongo

test-integration-postgres:
	docker compose run --rm --build orders-es-integration-tests

test-integration-mongo:
	docker compose run --rm --build orders-es-mongo-integration-tests

inspect:
	docker compose exec -T db psql -U eventsourcing -d orders_es -c "SELECT originator_id,originator_version,topic,convert_from(state, 'UTF8') AS payload FROM orderapplication_events ORDER BY originator_id,originator_version LIMIT 20;"

inspect-snapshots:
	docker compose exec -T db psql -U eventsourcing -d orders_es -c 'SELECT originator_id,originator_version FROM orderapplication_snapshots ORDER BY originator_id,originator_version LIMIT 20;'

inspect-mongo:
	docker compose exec -T mongo mongosh orders_es --quiet --eval 'db.order_streams.find().limit(20).forEach(printjson)'

idempotency-postgres:
	docker compose up -d --wait db adminer
	docker compose run --rm --build --no-deps idempotency-demo python -m scripts.demo_idempotency_backend --backend postgres

idempotency-mongo:
	docker compose up -d --wait mongo mongo-express
	docker compose run --rm --build --no-deps idempotency-demo python -m scripts.demo_idempotency_backend --backend mongo

idempotency-all: idempotency-postgres idempotency-mongo

reset:
	docker compose down -v
