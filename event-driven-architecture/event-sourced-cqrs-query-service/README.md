# Event-Sourced Saga + Kafka + MongoDB Order History Service (CQRS)

This laboratory extends [Event-Sourced Saga Orchestration](../event-sourced-saga-orchestration/) **without changing its business workflow**. It keeps the four independent Event-Sourced services (Order, Accounting, Kitchen and Saga Orchestrator) and introduces an **external, query-only Order History Service** with its **own MongoDB**. Kafka streams business **Integration Events** into the history projection; RabbitMQ continues to handle Saga commands and replies.

The use case is the **same `findOrder(orderId)` query**, implemented in two ways:

1. **API Composition**: the external History Service calls the internal Order, Accounting and Kitchen REST APIs **on every request**. Those calls are affected by network latency, timeouts, partial outages and mixed-time snapshots; we recap circuit breakers and other mitigation approaches rather than reimplementing them.
2. **CQRS**: the History Service reads **one MongoDB document**, asynchronously materialized from Kafka events. It is independent of source-service availability at query time, but may lag behind the authoritative events.

The MongoDB projection stores **current query state**, not an event log. This is a simplified Order History Service inspired by the query-only service discussed in *Microservices Patterns* (Richardson): its sources are Order, Accounting and Kitchen rather than a full Order/Delivery/Accounting system.

**CQRS does not require Event Sourcing, Kafka, MongoDB, or physically separate databases.** Those are deliberate design choices here to connect the chapter's Event Sourcing, event streaming, NoSQL and cross-service query topics.

## Architecture: four PostgreSQL Event Stores plus one MongoDB read model

```mermaid
flowchart TB
    Client[Client] --> History[External Order History Service]
    History -->|Composition: HTTP fan-out| Order[Order Service]
    History -->|Composition: HTTP fan-out| Accounting[Accounting Service]
    History -->|Composition: HTTP fan-out| Kitchen[Kitchen Service]
    History -->|CQRS: local document read| Mongo[(MongoDB: order_history)]
    Order --> OP[(Order PostgreSQL Event Store)]
    Accounting --> AP[(Accounting PostgreSQL Event Store)]
    Kitchen --> KP[(Kitchen PostgreSQL Event Store)]
    Saga[Saga Orchestrator] --> SP[(Saga PostgreSQL Event Store)]
    Rabbit{{RabbitMQ: commands and replies}}
    Order <-->|Saga messages| Rabbit
    Accounting <-->|Saga messages| Rabbit
    Kitchen <-->|Saga messages| Rabbit
    Saga <-->|Saga messages| Rabbit
    Order -.->|local Integration Outbox| Rabbit
    Accounting -.->|local Integration Outbox| Rabbit
    Kitchen -.->|local Integration Outbox| Rabbit
    Rabbit -->|durable integration queue| Bridge[RabbitMQ-to-Kafka Bridge]
    Bridge -->|key = order_id| Kafka[(Kafka: orders.integration)]
    Kafka -->|group = order-history-view| History
```

There are **five physically separate databases**: four PostgreSQL instances with the authoritative event streams and a fifth database **of a different type**, MongoDB, owned exclusively by the History Service. MongoDB contains **derived read documents**, not an authoritative Event Store. No service reads another service's database.

### Why use RabbitMQ and Kafka together?

- **RabbitMQ** retains the preceding **Saga Orchestration** of durable **commands and replies** (not choreography).
- Every participant appends its domain events and its outgoing Integration Event into the **same local PostgreSQL transaction** (Outbox pattern).
- The existing Outbox relays publish those selected notifications to RabbitMQ. A **durable bridge queue** receives only `integration.#` messages; the bridge publishes each record to Kafka with **`key=order_id`** and acknowledges RabbitMQ **only after Kafka delivery confirmation**.
- **Kafka** retains records in the `orders.integration` topic (3 partitions). The History Service is a separate consumer group, `order-history-view`, and explicitly commits partition offsets **only after the MongoDB projection update succeeds**.
- Crash/retry can still cause **duplicate Kafka records**: the History projection uses message IDs to ignore duplicates and per-source stream versions to reject stale **state** updates, atomically inside the same MongoDB order document. Producer idempotence alone does not provide end-to-end exactly-once semantics.

The bridge demonstrates incremental integration of a new event-streaming platform into an existing RabbitMQ-based system, without changing the source services to publish to Kafka directly. Debezium and Transaction Log Tailing are valid alternatives, explored separately in the CDC lab; neither the bridge nor Kafka is required by CQRS.

A Kafka **partition offset** is not an Event Store Aggregate **version**. Kafka records are keyed by `order_id`, so the same order's integration notifications normally share one partition (while source services retain independent versions). This preserves **Kafka arrival order** for that key, not a globally transactional order of cross-service business facts.

## Saga command boundary (same as the preceding lab)

The four event-sourced source services use the **same separated participant architecture** as the [Saga Orchestration lab](../event-sourced-saga-orchestration/):

```mermaid
flowchart LR
    SO[Saga Orchestrator] -->|Saga command| R{{RabbitMQ}}
    R --> SH[AccountingSagaHandler / KitchenSagaHandler / OrderSagaHandler]
    SH -->|typed local command| AS[AggregateApplicationService]
    AS -->|process command| D[Own Domain Aggregate]
    D -->|business events| AS
    AS -->|events + Inbox + reply Outbox| PG[(Local PostgreSQL Event Store)]
    PG -->|Outbox relay reply| R
    PG -.->|Integration Event via Outbox| K[Kafka bridge and Order History]
```

`lab/saga_handlers.py` converts incoming requests such as `command.account.authorize` into domain objects such as `AuthorizeAccount`. `lab/domain.py` defines **pure `process(command, state)`** decisions and `apply(role, state, event)` replay, with no RabbitMQ knowledge. `lab/application.py` coordinates Event Store persistence and the Outbox reply message; `lab/orchestration.py` owns the Saga state machine and chooses the next command. **Kafka consumers and MongoDB projection handlers are separate read-side concerns**, not participant Saga handlers: they consume *Integration Events* to update query documents and never issue commands to authoritative Aggregates.

These responsibilities and Saga message contracts are identical to the preceding standalone Saga lab; **only the external Kafka/MongoDB read side has been added**.

**Participant replies use the same Outbox-only strategy as the separate Orchestration lab:** the authoritative participant `events` table contains `AccountAuthorized`, `TicketAccepted` and similar domain events; reply envelopes (`reply.*`) are stored in `outbox`, not as `SagaReplyRequested` pseudo-events. The latter technique is a valid alternative discussed in the lecture slides, but not implemented here. The CQRS Kafka bridge publishes **integration events**, not Saga reply messages.

## Run the demo

Requirements: Docker Compose v2, `make`, and enough RAM for **four PostgreSQL containers, MongoDB, Kafka and RabbitMQ**. Stop the previous Saga lab first because host ports overlap.

```bash
make up
make demo-comparison
make inspect-query
make kafka-info
make kafka-groups
make demo-outage
make demo-catchup
make rebuild-projection
make test
make down
```

The main external REST API is the **Order History Service**, Swagger **<http://localhost:8215/docs>**:

```text
GET /find-order/{order_id}/composition   # live 3-service HTTP composition
GET /find-order/{order_id}/cqrs          # local MongoDB projection
```

`make demo-comparison` creates an Order, waits for Saga completion and the Kafka-driven MongoDB projection, then calls both `findOrder` strategies **for the same order**. Responses include Order, payment and Kitchen status. Timings are observations, **not a benchmark**.

### Updating an existing installation

If you update the lab source files, run `make up` to rebuild the running application services. The comparison targets also rebuild the one-off `demo` image before executing the scripts, since this tools-profile service is not started by `make up`. Docker reuses unchanged build layers.

If a comparison prints both HTTP 200 results and then fails with a 404 for the removed `/order-history/{order_id}` endpoint, the demo image (or the local script) is outdated. Check that `scripts/compare.py` no longer requests that endpoint, then run:

```bash
docker compose build demo
make demo-comparison
```

Rebuilding the demo image does not delete database volumes or reset Kafka offsets. Do not use `make reset` to resolve this issue.

Use **Kafbat Kafka UI** at **<http://localhost:8087>** to inspect `orders.integration`, its three partitions, keyed records, the `order-history-view` group and lag. RabbitMQ Management remains at **<http://localhost:15683>** (`lab` / `lab`). The four source services' Swagger ports are `8211` (Order), `8212` (Accounting), `8213` (Kitchen), and `8214` (Orchestrator).

### Web interfaces

The database and messaging inspection UIs start automatically with `make up`. No additional Compose commands are required.

| Interface | URL | What to inspect |
|---|---|---|
| Order History Swagger UI | <http://localhost:8215/docs> | Live composition and CQRS query |
| Adminer | <http://localhost:8184> | Four authoritative PostgreSQL Event Stores (`demo` / `demo`, database `events`) |
| Mongo Express | <http://localhost:8187> | Derived MongoDB read model (`order_history.order_history`), no web login |
| Kafka UI | <http://localhost:8087> | Integration Events, partitions and consumer offsets |
| RabbitMQ Management | <http://localhost:15683> | Saga commands/replies and integration routes (`lab` / `lab`) |

See the guided inspection below for the database and collection names and how to compare the same Order ID across the interfaces. All exposed ports are bound to localhost.

## Guided demo: what to see in each system

Run the following **in order** after `make up`, from this directory. This stack includes the four Event-Sourced services of the Saga lab **plus** Kafka, the bridge, MongoDB, and the external Order History Service. It uses a small custom PostgreSQL Event Store (`psycopg`) and explicit `process()`/`apply()` code, **not** Python's `eventsourcing` package, which appears in `event-sourced-orders/`.

| Run | What the script does | What you should observe |
|---|---|---|
| `make demo-comparison` | Creates a new Order, waits for Saga `COMPLETED`, waits for the MongoDB read model to catch up, then queries the **same** order with both strategies. | Both `/composition` and `/cqrs` return HTTP **200** with compatible Order/payment/Kitchen statuses. |
| `make inspect-query` | Executes a MongoDB query against `order_history.order_history`. | `order_status`, `payment_status`, `kitchen_status`, `source_versions`, `processed_message_ids`, and `revision` for projected orders. |
| `make kafka-groups` | Inspects Kafka consumer-group progress. | Group `order-history-view`, offsets and lag for `orders.integration`; these are **not Aggregate versions**. |
| `make demo-outage` | Creates another completed Order, then stops Kitchen temporarily and queries it again. | Live API Composition returns **503**; the CQRS route continues to serve the last MongoDB projection. The Make recipe starts Kitchen again on exit. |
| `make demo-catchup` | Stops the History consumer, creates an Order and restarts History. | Kafka retains Integration Events while History is offline; the consumer catches up from its own committed offsets. |
| `make rebuild-projection` | Clears the **derived** MongoDB documents, resets History group's offsets to earliest **retained** Kafka records, and restarts the consumer. | Reconstructed projections, without deleting any of the four authoritative PostgreSQL Event Stores. Run the comparison first to create a consumer group with offsets. |

**Trace a single Order ID** from the `make demo-comparison` output: (1) `GET /events/{id}` of each source service shows local Aggregate events; (2) Kafbat Kafka UI **<http://localhost:8087> → Topics → `orders.integration`** shows Kafka integration messages keyed by that Order ID; (3) **Consumer Groups → `order-history-view`** shows the History consumer's offsets; (4) MongoDB collection `order_history` contains the materialized current view. The view can be **eventually consistent**—do not infer synchronous completion from an Event Store append.

### Browse the four PostgreSQL Event Stores using Adminer

Adminer starts automatically with `make up`.

Open **<http://localhost:8184>** → select **PostgreSQL** → **Username:** `demo`, **Password:** `demo`, **Database:** `events`. Select **Server** `order-db`, `accounting-db`, `kitchen-db`, or `saga-db` (the names of four independent Compose services). After login, click **SQL command** and inspect:

```sql
SELECT aggregate_id, version, event_type, payload
FROM events ORDER BY occurred_at, version LIMIT 100;
SELECT aggregate_id, aggregate_type, version FROM aggregate_heads;
SELECT message_id, processed_at FROM inbox ORDER BY processed_at DESC LIMIT 20;
SELECT outbox_id, routing_key, published_at FROM outbox ORDER BY outbox_id DESC LIMIT 30;
```

### Browse the CQRS read model using Mongo Express

Mongo Express starts automatically with `make up` and connects to the `history-db` service on the internal Compose network. It is not another database: it is a web interface for inspecting the existing MongoDB read model.

1. Run `make demo-comparison` and copy the `order_id` from the returned query result. This command waits for the projection to catch up.
2. Open **<http://localhost:8187>**. No username or password is required for this local teaching GUI.
3. Select database **`order_history`**, then collection **`order_history`**. If the collection is empty, create an order through the demo and refresh the page.
4. Open the document whose `_id` matches the Order ID from step 1 (a string, not an ObjectId). Inspect its JSON fields:
   - `order_status`, `payment_status`, `kitchen_status`, `total`: materialized query state from multiple source services.
   - `source_versions`: independent checkpoints of the source aggregate streams, not Kafka offsets.
   - `processed_message_ids`: deduplication information used by the projection, not the events themselves.
   - `revision`: optimistic concurrency counter for the MongoDB document; `updated_at`: time of the last applied message.
5. Open [Order History Swagger UI](http://localhost:8215/docs). Execute `GET /find-order/{order_id}/cqrs` using that same ID, then `GET /find-order/{order_id}/composition`. Compare the business fields returned by both strategies with the MongoDB document. Internal deduplication metadata is not exposed by the query API.
6. Run `make demo-outage` to compare live composition and the stored read model when Kitchen is temporarily unavailable. The CQRS result reflects the last projected state, not a guarantee of current source state.

Use Mongo Express for inspection only: editing or deleting documents manually bypasses projection logic. Adminer cannot browse MongoDB. As CLI and desktop alternatives, use `make inspect-query` or MongoDB Compass with connection `mongodb://localhost:27019/`, database `order_history`, collection `order_history`.

The GUI has authentication disabled and is exposed only on `127.0.0.1`; this configuration is for local experimentation, not production.

**Practical comparison:** Adminer answers "what did the authoritative service persist?"; Kafka UI answers "which integration records were published and what has the consumer read?"; MongoDB answers "what is the external query service currently able to return?". These are **three different storage/processing boundaries**.

## Live API Composition versus the CQRS read model

```mermaid
sequenceDiagram
    participant Client
    participant H as Order History Service
    participant O as Order API
    participant A as Accounting API
    participant K as Kitchen API
    participant Mongo as MongoDB
    Client->>H: findOrder(id) / composition
    par Live fan-out
        H->>O: GET /internal/orders/id
        O-->>H: Order current state
    and
        H->>A: GET /internal/authorizations/id
        A-->>H: Payment state
    and
        H->>K: GET /internal/tickets/id
        K-->>H: Kitchen state
    end
    H-->>Client: Join three live responses
    Client->>H: findOrder(id) / cqrs
    H->>Mongo: findOne(_id = orderId)
    Mongo-->>H: Precomputed order view
    H-->>Client: One local document result
```

The composition endpoint has a bounded **1.5-second timeout**. It returns HTTP **503** if an internal dependency is unavailable, and does **not** implement circuit breakers, retries or a distributed consistent snapshot. Those are already covered in previous labs and can be recapped briefly.

```bash
make demo-outage
```

The demo stops Kitchen after materializing the order. **API Composition fails with 503**; the MongoDB CQRS query still returns its **last projected view**. That is a useful availability trade-off, **not proof of up-to-the-moment consistency**.

## Event-stream-driven materialized projection

```mermaid
sequenceDiagram
    participant Src as Order / Accounting / Kitchen
    participant Pg as Local PostgreSQL Outbox
    participant R as RabbitMQ
    participant B as Bridge
    participant Kafka
    participant H as Order History Consumer
    participant Mongo
    Src->>Pg: Commit domain event and Integration Event intent
    Pg->>R: Publish integration notification (at least once)
    R->>B: Durable integration queue delivery
    B->>Kafka: Produce orders.integration, key=orderId
    Kafka-->>B: Broker delivery confirmation
    B->>R: ACK only after Kafka confirmation
    Kafka->>H: Poll event by group / partition offset
    H->>Mongo: Atomic update of order document and source checkpoint
    Mongo-->>H: Commit OK
    H->>Kafka: Commit Kafka offset
```

Each `order_history` MongoDB document contains a **denormalized current-state view**: `order_status`, `payment_status`, `kitchen_status`, `consumer_id`, `restaurant_id`, and `total`. For example, after a successful Saga, all three statuses should indicate success (`APPROVED`, `AUTHORIZED`, `ACCEPTED`). These fields are updated as Integration Events arrive, rather than assembled from source APIs at query time.

The document also contains technical metadata: `processed_message_ids` (deduplication), `source_versions` (one checkpoint per source Aggregate), `revision` (optimistic concurrency counter), and `updated_at`. Projection updates use an atomic conditional **single-document compare-and-swap**. A duplicate message does not increment the revision; a delayed older record cannot overwrite newer state, although a late creation event can fill missing order metadata. No multi-document transaction is needed for this one-order read model. The internal projection statistics count orders and distinct processed messages, not stored events.

**Storage boundaries:** PostgreSQL owns the authoritative domain events, Kafka retains the Integration Events used for streaming and replay, and MongoDB stores the current state needed by the query. The read model does not copy the event history. The in-document message-ID list is deliberately simple and grows with distinct messages; a production system would need a deduplication retention strategy or a separate Inbox, taking atomicity and MongoDB's document size limit into account.

### Updating an existing lab without losing data

If MongoDB already contains documents from an earlier version of this lab, updating the application image alone will not remove the old `timeline` field. After `make up` (which rebuilds the service), run the following once to remove only that obsolete field. All current-state fields, checkpoints, message IDs, Kafka offsets and authoritative PostgreSQL events are preserved:

```bash
docker compose exec -T history-db mongosh --quiet order_history --eval 'db.order_history.updateMany({timeline: {$exists: true}}, {$unset: {timeline: ""}})'
```

Alternatively, use `make rebuild-projection` after confirming the required Integration Events are still retained in Kafka. Do not reset the entire Compose stack just to remove this field.

## Kafka retention, replay and catch-up

```bash
make demo-catchup
```

This stops the History Service, creates a new Saga order, and starts History again. Kafka continues retaining the Integration Events while the consumer is offline. The group's committed offsets let it **resume without re-reading the whole topic**.

```bash
make rebuild-projection
```

This **stops the Kafka consumer**, clears **only** MongoDB's derived history documents, resets `order-history-view`'s Kafka offsets to the **earliest retained positions**, and starts the consumer again to rebuild the projection. The four PostgreSQL Event Stores are **untouched**. Run `make demo-comparison` at least once before this command so the consumer group has committed offsets.

**Critical limitation:** Kafka retention is finite unless configured otherwise. Replaying from the earliest *retained* Kafka offset can reconstruct a complete view only while the required Integration Event history is still available. A production rebuild needs a retained authoritative event archive, a durable source replay mechanism, or a coordinated snapshot/backfill strategy. This differs from the **unbounded local Event Store stream replay** demonstrated in lab 02.

## What to inspect in the code

| Concern | File |
|---|---|
| Typed domain commands, pure `process()` and `apply()` | [`lab/domain.py`](lab/domain.py) |
| Dedicated participant Saga handlers and message-to-command mapping | [`lab/saga_handlers.py`](lab/saga_handlers.py) |
| Local Aggregate command application and Saga reply Outbox | [`lab/application.py`](lab/application.py) |
| Event-sourced Saga Orchestrator state machine | [`lab/orchestration.py`](lab/orchestration.py) |
| HTTP and RabbitMQ inbound routing | [`lab/handlers.py`](lab/handlers.py) |
| PostgreSQL Event Store and transactional Outbox/Inbox | [`lab/storage.py`](lab/storage.py) |
| RabbitMQ Saga command / reply transport | [`lab/messaging.py`](lab/messaging.py) |
| RabbitMQ → Kafka bridge with delivery confirmation | [`lab/stream_bridge.py`](lab/stream_bridge.py) |
| Consumer group, manual Kafka commits | [`lab/kafka_worker.py`](lab/kafka_worker.py) |
| MongoDB materialized order view and deduplication | [`lab/read_model.py`](lab/read_model.py) |
| Integration Event → projected fields | [`lab/projection_rules.py`](lab/projection_rules.py) |
| API Composition and CQRS query endpoints | [`lab/query_api.py`](lab/query_api.py) |
| Demo comparison, outage and catch-up | [`scripts/compare.py`](scripts/compare.py) |

### Connection to the course slides

| Slide group | What this lab shows |
|---|---|
| 24–30 | Event-sourced participants and Saga Orchestrator with four independent Event Stores. |
| 31–35 | Order History Query Service, API Composition vs CQRS and an independent read database. |
| 36–40 | MongoDB read model, idempotent event handlers and projection update strategies. |
| 41–44 | Kafka consumer-group offsets, eventual consistency, catch-up and reconstruction. |

**Scope and limitations:** This is a local teaching demo, not a production messaging platform. The unprotected MongoDB connection and reset endpoints are strictly for a trusted localhost environment; no production authentication, ACLs, DLQ, monitoring or schema migrations are provided. RabbitMQ and Kafka provide **at-least-once** delivery, not globally exactly-once processing. Source services do not share databases. The existing Saga Isolation countermeasures, circuit breakers and distributed tracing remain separate concerns.
