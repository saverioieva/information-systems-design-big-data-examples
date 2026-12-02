.PHONY: demo-reject-account demo-reject-kitchen demo-delivery-retry demo-delivery inspect-delivery up down reset logs test demo-happy demo-compensation demo-duplicate demo-recovery inspect inspect-order inspect-accounting inspect-kitchen
up:
	docker compose up -d --build --wait order accounting kitchen delivery adminer

down:
	docker compose down

reset:
	docker compose down -v

logs:
	docker compose logs -f order accounting kitchen delivery

test:
	docker compose run --rm --build --no-deps unit-tests

demo-happy:
	docker compose run --rm --no-deps --build demo --scenario happy

demo-compensation:
	docker compose run --rm --no-deps --build demo --scenario compensation

demo-duplicate:
	docker compose run --rm --no-deps --build demo --scenario duplicate

demo-recovery:
	@set -e; trap 'docker compose start kitchen >/dev/null' EXIT; \
	 docker compose stop kitchen; \
	 docker compose run --rm --no-deps --build demo --scenario create-only; \
	 docker compose start kitchen; \
	 docker compose run --rm --no-deps demo --scenario show-last

inspect:
	@for service in order accounting kitchen delivery; do \
	 echo "===== $$service"; docker compose exec -T $$service python -c 'from app.shared.storage import EventStore; print(EventStore().stats())'; \
	 done

inspect-order:
	docker compose exec -T order-db psql -U demo -d events -c "SELECT aggregate_id,version,event_type,payload FROM events ORDER BY occurred_at,version LIMIT 30"

inspect-accounting:
	docker compose exec -T accounting-db psql -U demo -d events -c "SELECT aggregate_id,version,event_type,payload FROM events ORDER BY occurred_at,version LIMIT 30"

inspect-kitchen:
	docker compose exec -T kitchen-db psql -U demo -d events -c "SELECT aggregate_id,version,event_type,payload FROM events ORDER BY occurred_at,version LIMIT 30"

inspect-delivery:
	docker compose exec -T delivery-db psql -U demo -d events -c "SELECT aggregate_id,version,event_type,payload FROM events ORDER BY occurred_at,version LIMIT 30"

# Explicit pre-pivot rejections and a post-pivot outage.
demo-reject-account:
	docker compose run --rm --no-deps --build demo --scenario reject-account

demo-reject-kitchen:
	docker compose run --rm --no-deps --build demo --scenario reject-kitchen

demo-delivery-retry:
	@set -e; trap 'docker compose start delivery >/dev/null' EXIT; \
	 docker compose stop delivery; \
	 docker compose run --rm --no-deps --build demo --scenario create-only; \
	 docker compose run --rm --no-deps demo --scenario wait-delivery; \
	 docker compose start delivery; \
	 docker compose run --rm --no-deps demo --scenario show-last

demo-delivery:
	docker compose run --rm --no-deps --build demo --scenario delivery

# Inspect native framework snapshots (separate from CQRS projection checkpoints).
.PHONY: inspect-snapshots
inspect-snapshots:
	docker compose exec -T order-db psql -U demo -d events -c "SELECT originator_id,originator_version,topic,convert_from(state,'UTF8')::jsonb AS snapshot FROM labapplication_snapshots ORDER BY originator_version DESC LIMIT 10"

.PHONY: test-postgres
test-postgres:
	docker compose run --rm --build --no-deps --entrypoint python -e TEST_DATABASE_URL=postgresql://demo:demo@order-db:5432/events unit-tests -m pytest -q tests/test_framework_postgres.py
