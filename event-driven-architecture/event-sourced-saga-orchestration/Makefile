.PHONY: demo-reject-account demo-reject-kitchen demo-delivery-retry demo-delivery inspect-delivery up down reset logs test demo-happy demo-compensation demo-recovery demo-reply-pseudo-event inspect inspect-order inspect-accounting inspect-kitchen inspect-saga
up:
	docker compose up -d --build --wait order accounting kitchen orchestrator delivery adminer

down:
	docker compose down

reset:
	docker compose down -v

logs:
	docker compose logs -f order accounting kitchen delivery orchestrator

test:
	docker compose run --rm --build --no-deps unit-tests

demo-happy:
	docker compose run --rm --no-deps --build demo --scenario happy

demo-compensation:
	docker compose run --rm --no-deps --build demo --scenario compensation

demo-recovery:
	@set -e; trap 'docker compose start accounting >/dev/null' EXIT; \
	 docker compose stop accounting; \
	 docker compose run --rm --no-deps --build demo --scenario create-only; \
	 docker compose run --rm --no-deps demo --scenario wait-started; \
	 docker compose restart orchestrator; \
	 docker compose start accounting; \
	 docker compose run --rm --no-deps demo --scenario show-last

# Slide 28: pause the pseudo-event publisher AFTER commands can be persisted,
# prove the Saga waits, then restart Accounting and drain the Event Store.
# A trap returns Accounting to the default Outbox strategy even on failure.
demo-reply-pseudo-event: up
	@set -eu; \
	 trap 'docker compose up -d --force-recreate --no-deps --wait accounting >/dev/null' EXIT; \
	 echo 'Step 1: Accounting uses pseudo-events; reply publisher intentionally paused'; \
	 ACCOUNTING_REPLY_MODE=pseudo-event ACCOUNTING_PSEUDO_REPLY_PUBLISHER_ENABLED=0 \
	   docker compose up -d --force-recreate --no-deps --wait accounting; \
	 docker compose run --rm --no-deps --build demo --scenario pseudo-start; \
	 echo 'Step 2: recreate Accounting with its Event Store reply publisher enabled'; \
	 ACCOUNTING_REPLY_MODE=pseudo-event ACCOUNTING_PSEUDO_REPLY_PUBLISHER_ENABLED=1 \
	   docker compose up -d --force-recreate --no-deps --wait accounting; \
	 docker compose run --rm --no-deps demo --scenario pseudo-finish; \
	 echo 'Step 3: inspect the persisted pseudo-events and publishing checkpoints'; \
	 docker compose exec -T accounting-db psql -U demo -d events -c \
	   "SELECT e.aggregate_id,e.version,e.event_type, \
	       e.payload->>'causation_message_id' AS incoming_message_id, \
	       e.payload->'reply'->>'message_id' AS outgoing_reply_id, \
	       p.published_at FROM events e \
	       LEFT JOIN saga_reply_publications p ON p.event_id=e.event_id \
	       WHERE e.event_type='SagaReplyRequestedEvent' \
	       ORDER BY e.occurred_at DESC,e.version DESC LIMIT 12"; \
	 echo 'Accounting is now being restored to default Outbox mode.'

inspect:
	@for service in order accounting kitchen delivery orchestrator; do docker compose exec -T $$service python -c 'from app.shared.storage import EventStore; print(EventStore().stats())'; done

inspect-order:
	docker compose exec -T order-db psql -U demo -d events -c "SELECT aggregate_id,version,event_type,payload FROM events ORDER BY occurred_at,version LIMIT 30"

inspect-accounting:
	docker compose exec -T accounting-db psql -U demo -d events -c "SELECT aggregate_id,version,event_type,payload FROM events ORDER BY occurred_at,version LIMIT 30"

inspect-kitchen:
	docker compose exec -T kitchen-db psql -U demo -d events -c "SELECT aggregate_id,version,event_type,payload FROM events ORDER BY occurred_at,version LIMIT 30"

inspect-saga:
	docker compose exec -T saga-db psql -U demo -d events -c "SELECT aggregate_id,version,event_type,payload FROM events ORDER BY occurred_at,version LIMIT 40"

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
	 docker compose run --rm --no-deps demo --scenario show-delivery-retry

demo-delivery:
	docker compose run --rm --no-deps --build demo --scenario delivery

# Inspect native framework snapshots (separate from CQRS projection checkpoints).
.PHONY: inspect-snapshots
inspect-snapshots:
	docker compose exec -T order-db psql -U demo -d events -c "SELECT originator_id,originator_version,topic,convert_from(state,'UTF8')::jsonb AS snapshot FROM labapplication_snapshots ORDER BY originator_version DESC LIMIT 10"

.PHONY: test-postgres
test-postgres:
	docker compose run --rm --build --no-deps --entrypoint python -e TEST_DATABASE_URL=postgresql://demo:demo@order-db:5432/events unit-tests -m pytest -q tests/test_framework_postgres.py
