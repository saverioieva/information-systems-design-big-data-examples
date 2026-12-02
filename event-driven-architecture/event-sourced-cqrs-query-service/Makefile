.PHONY: demo-reject-account demo-reject-kitchen demo-delivery-retry up down reset logs test demo-happy demo-compensation demo-recovery demo-comparison demo-delivery demo-outage demo-catchup rebuild-projection inspect inspect-order inspect-accounting inspect-kitchen inspect-delivery inspect-saga inspect-query kafka-info kafka-groups kafka-ui

up:
	docker compose up -d --build --wait order accounting kitchen orchestrator delivery history stream-bridge kafka-ui adminer mongo-express

down:
	docker compose down

reset:
	docker compose down -v

logs:
	docker compose logs -f order accounting kitchen orchestrator delivery history stream-bridge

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

inspect:
	@for service in order accounting kitchen orchestrator delivery; do docker compose exec -T $$service python -c 'from app.shared.storage import EventStore; print(EventStore().stats())'; done

inspect-order:
	docker compose exec -T order-db psql -U demo -d events -c "SELECT aggregate_id,version,event_type,payload FROM events ORDER BY occurred_at,version LIMIT 30"

inspect-accounting:
	docker compose exec -T accounting-db psql -U demo -d events -c "SELECT aggregate_id,version,event_type,payload FROM events ORDER BY occurred_at,version LIMIT 30"

inspect-kitchen:
	docker compose exec -T kitchen-db psql -U demo -d events -c "SELECT aggregate_id,version,event_type,payload FROM events ORDER BY occurred_at,version LIMIT 30"

inspect-delivery:
	docker compose exec -T delivery-db psql -U demo -d events -c "SELECT aggregate_id,version,event_type,payload FROM events ORDER BY occurred_at,version LIMIT 30"

inspect-saga:
	docker compose exec -T saga-db psql -U demo -d events -c "SELECT aggregate_id,version,event_type,payload FROM events ORDER BY occurred_at,version LIMIT 40"

# Both strategies query the SAME order through the SAME external History API.
demo-comparison:
	docker compose run --rm --no-deps --build --entrypoint python demo -m scripts.compare --scenario compare

demo-delivery:
	docker compose run --rm --no-deps --build --entrypoint python demo -m scripts.compare --scenario delivery

demo-outage:
	docker compose run --rm --no-deps --build --entrypoint python demo -m scripts.compare --scenario compare
	@set -e; trap 'docker compose start kitchen >/dev/null' EXIT; \
	 docker compose stop kitchen; \
	 docker compose run --rm --no-deps --build --entrypoint python demo -m scripts.compare --scenario outage-last

# Kafka retains integration events while the History consumer is offline.
demo-catchup:
	docker compose stop history
	@trap 'docker compose start history >/dev/null' EXIT; \
	 docker compose run --rm --no-deps --build demo --scenario create-only; \
	 docker compose start history; \
	 docker compose run --rm --no-deps --build --entrypoint python demo -m scripts.compare --scenario compare-last

# Stop the consumer before resetting its committed Kafka offsets. Then rebuild
# the MongoDB projection from the topic's EARLIEST RETAINED records.
# Run demo-comparison first to create and consume sample records.
rebuild-projection:
	docker compose stop history
	docker compose run --rm --no-deps --build --entrypoint python history -m scripts.reset_history
	docker compose exec -T kafka /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:19092 --group order-history-view --topic orders.integration --reset-offsets --to-earliest --execute
	docker compose start history
	docker compose run --rm --no-deps --build --entrypoint python demo -m scripts.compare --scenario compare-last

inspect-query:
	docker compose exec -T history-db mongosh --quiet order_history --eval 'db.order_history.find({}).limit(10).forEach(printjson)'

kafka-info:
	docker compose exec -T kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:19092 --describe --topic orders.integration

kafka-groups:
	docker compose exec -T kafka /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:19092 --describe --group order-history-view

kafka-ui:
	@echo "Kafka UI: http://localhost:8087 (topic orders.integration, group order-history-view)"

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

# Inspect native framework snapshots (separate from CQRS projection checkpoints).
.PHONY: inspect-snapshots
inspect-snapshots:
	docker compose exec -T order-db psql -U demo -d events -c "SELECT originator_id,originator_version,topic,convert_from(state,'UTF8')::jsonb AS snapshot FROM labapplication_snapshots ORDER BY originator_version DESC LIMIT 10"

# Query API stays online while integration events are held in RabbitMQ.
.PHONY: demo-consistency-token snapshot-projection rebuild-from-snapshots demo-snapshot-rebuild
demo-consistency-token:
	@set -e; trap 'docker compose start stream-bridge >/dev/null' EXIT; \
	 docker compose stop stream-bridge; \
	 docker compose run --rm --no-deps --build --entrypoint python demo -m scripts.consistency_token stale; \
	 docker compose start stream-bridge; \
	 docker compose run --rm --no-deps --entrypoint python demo -m scripts.consistency_token ready

# The single History consumer must be stopped before copying state and offsets.
snapshot-projection:
	docker compose stop history
	docker compose run --rm --no-deps --build --entrypoint python history -m scripts.projection_checkpoint save
	docker compose start history

# On failure leave History stopped; never resume with mismatched views/offsets.
rebuild-from-snapshots:
	docker compose stop history
	docker compose run --rm --no-deps --build --entrypoint python history -m scripts.projection_checkpoint restore
	docker compose start history
	docker compose run --rm --no-deps --build --entrypoint python demo -m scripts.compare --scenario compare-last

demo-snapshot-rebuild:
	$(MAKE) demo-comparison
	$(MAKE) snapshot-projection
	docker compose run --rm --no-deps --build --entrypoint python demo -m scripts.compare --scenario delivery-last
	$(MAKE) rebuild-from-snapshots

.PHONY: test-postgres
test-postgres:
	docker compose run --rm --build --no-deps --entrypoint python -e TEST_DATABASE_URL=postgresql://demo:demo@order-db:5432/events unit-tests -m pytest -q tests/test_framework_postgres.py

.PHONY: inspect-query-metadata inspect-query-snapshots test-mongo
inspect-query-metadata:
	docker compose exec -T history-db mongosh --quiet order_history --eval 'db.projection_metadata.find({}).limit(10).forEach(printjson)'

inspect-query-snapshots:
	docker compose exec -T history-db mongosh --quiet order_history --eval 'db.aggregate_snapshots.find({}).limit(10).forEach(printjson)'

# Real replica-set transactions, using a fresh disposable database per test.
test-mongo:
	docker compose run --rm --build --no-deps -e 'TEST_MONGODB_URI=mongodb://history-db:27017/?replicaSet=rs0&directConnection=true' --entrypoint python unit-tests -m pytest -q tests/test_mongo_projection.py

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
