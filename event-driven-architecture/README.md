# Event-Driven Architecture - Examples (Chapter 5)

Runnable examples for **Chapter 5 - Event-Driven Architecture** of the **Information Systems Design and Big Data** course (Polytechnic University of Bari). The laboratories follow the slides and use a compact **Hexagonal (Ports & Adapters)** structure wherever appropriate.

**Seven independent laboratories** progress from **Kafka/CDC transport** to **Event Sourcing**, **Saga Choreography vs. Orchestration**, and finally **Kafka/MongoDB CQRS**. Each has its own `README.md`, `Makefile`, Docker Compose stack and runnable examples.

The **DDD Aggregates and Domain Events** example remains in [Chapter 4 - Microservices Coordination and Orchestration](../microservices-coordination-and-orchestration/ddd-aggregates/). Chapter 5 builds on those aggregate boundaries but does **not** move the Chapter 4 lab into this folder.

## Recommended lab sequence

| # | Directory | Main architectural concept | Related course topic |
|---|---|---|---|
| 1 | [`kafka-fundamentals/`](kafka-fundamentals/) | Topics, three partitions, keys, consumer groups, offsets and replay | **CDC with PostgreSQL, Debezium and Kafka** (slide 5); Kafka concepts from Chapter 3 |
| 2 | [`cdc-debezium-rabbitmq/`](cdc-debezium-rabbitmq/) | PostgreSQL WAL, Debezium raw CDC vs Outbox Integration Events, Kafka-to-RabbitMQ bridge, SQLite Audit Inbox and DLQ | **CDC with PostgreSQL, Debezium and Kafka** (slide 5) |
| 3 | [`aggregate-only/`](aggregate-only/) | `Order` invariants, PostgreSQL current-state storage and atomic optimistic version check | **The Trouble with Traditional Persistence** (slide 8) |
| 4 | [`event-sourced-orders/`](event-sourced-orders/) | One Order Service with interchangeable PostgreSQL and MongoDB Event Store adapters, snapshots, history replay, version checks and idempotent commands | **Aggregate-Only vs Event-Sourced Order** (slide 23) |
| 5 | [`event-sourced-saga-choreography/`](event-sourced-saga-choreography/) | Saga **Choreography**, no orchestrator: participants react to Integration Events; local PostgreSQL Event Stores, Inbox/Outbox, compensation | **Event Sourcing with Choreography** (slide 25) |
| 6 | [`event-sourced-saga-orchestration/`](event-sourced-saga-orchestration/) | Event-sourced Saga **Orchestrator and participants**, five PostgreSQL databases, payment pivot and retriable Delivery creation, atomic Outbox/Inbox; optional `SagaReplyRequestedEvent` publisher demo | **Sagas and Event Sourcing** (slides 26–30) |
| 7 | [`event-sourced-cqrs-query-service/`](event-sourced-cqrs-query-service/) | External **Order History Service**; `findOrder` via API Composition versus CQRS, **MongoDB read model + Kafka streaming; same Saga workflow and autonomous Delivery lifecycle** | **CQRS and Query-Only Services** (slides 31–43) |

**Optional storage-level comparison after the integrated idempotency exercise:** [`PostgreSQL vs MongoDB Idempotency`](event-sourced-orders/IDEMPOTENCY_POSTGRES_MONGODB.md). It complements **Idempotent Message Processing** (slide 19) and runs as part of the Event-Sourced Orders lab.

The labs run as **separate Docker Compose stacks**. The CDC example includes its own Kafka instance and does not depend on Kafka Fundamentals. Run one stack at a time to simplify resource use. The Kafka Fundamentals, CDC and Order History stacks each include **Kafbat UI** for inspecting topics, partitions, messages and consumer groups. The UIs are bound to localhost: **<http://localhost:8085>** (Kafka Fundamentals), **<http://localhost:8086>** (CDC), and **<http://localhost:8087>** (Order History CQRS).

## Practical navigation: which demo and which inspection UI?

All commands below run **inside the corresponding example directory**. Read each example's **Guided demo / walkthrough** section before executing commands; it explains the expected responses and the exact persistence layer to observe.

| Lab | First runnable demonstration | Observe in the browser | Read-only database inspection |
|---|---|---|---|
| [Kafka Fundamentals](kafka-fundamentals/) | `make up`, `make produce`, `make consume` | [Kafka UI :8085](http://localhost:8085) | Kafka topics, partitions, offsets; **no Adminer** |
| [CDC / Debezium](cdc-debezium-rabbitmq/) | `make up`, `make register`, `make create` | [Adminer :8084](http://localhost:8084), [Kafka UI :8086](http://localhost:8086), [RabbitMQ :15675](http://localhost:15675) | PostgreSQL tables `orders` and `outbox_events`, then Audit SQLite using `make audit` |
| [Aggregate-Only](aggregate-only/) | `make up`, `make demo` | Swagger [ :8101/docs](http://localhost:8101/docs); [Adminer :8181](http://localhost:8181) | Current-state `orders` and `order_line_items` |
| [Event-Sourced Orders](event-sourced-orders/) | `make up`, `make demo` | Swagger PostgreSQL [ :8102/docs](http://localhost:8102/docs), MongoDB [ :8103/docs](http://localhost:8103/docs); [Adminer :8182](http://localhost:8182); [Mongo Express :8186](http://localhost:8186) | PostgreSQL `orderapplication_events`, `orderapplication_snapshots`, `order_head`; MongoDB `orders_es.order_streams` |
| [Event-Sourced Choreography](event-sourced-saga-choreography/) | `make up`, `make demo-happy` | [RabbitMQ :15685](http://localhost:15685); [Adminer :8185](http://localhost:8185) | Four PostgreSQL Event Stores; Integration Events, Inbox/Outbox, compensation; **no orchestrator** |
| [Event-Sourced Saga](event-sourced-saga-orchestration/) | `make up`, `make demo-happy` (then `make demo-reply-pseudo-event` for slide 28) | [RabbitMQ :15683](http://localhost:15683); [Adminer :8183](http://localhost:8183) | Five independent PostgreSQL Event Stores (native events/snapshots, Inbox/Outbox, inspection views) |
| [Saga + CQRS Order History](event-sourced-cqrs-query-service/) | `make up`, `make demo-comparison` | [Kafka UI :8087](http://localhost:8087); [Adminer :8184](http://localhost:8184); [Mongo Express :8187](http://localhost:8187); [Swagger :8215/docs](http://localhost:8215/docs) | Five PostgreSQL stores via Adminer (including Delivery); derived `order_history.order_history` via Mongo Express |

**Adminer launch:** `make up` starts Adminer automatically in all six labs that use PostgreSQL. Kafka Fundamentals has no relational database and does not include Adminer. In the Adminer login screen, use the **Compose database service name** (`db`, `postgres`, `order-db`, etc.) as Server, **not `localhost`**. Adminer does **not** browse MongoDB. In Labs 4 and 7, `make up` also starts Mongo Express: <http://localhost:8186> for the authoritative Event Store (`orders_es.order_streams`, create an order via Swagger on port 8103) and <http://localhost:8187> for the derived CQRS read model (`order_history.order_history`, run `make demo-comparison`).

**Aligned Saga workflow (Labs 5–7):** Create Order → Validate Account → Create Ticket → **Authorize Payment (pivot)** → Approve Ticket → Approve Order → Create Delivery (last retriable step). Before the pivot, a business rejection compensates pending work. After the pivot, unavailable participants recover through durable messages and retry/redelivery. Delivery then evolves independently (`CREATED` → `STARTED` → `COMPLETED`). Lab 5 uses decentralized Integration Events; Labs 6 and 7 use an event-sourced Orchestrator. Only Lab 7 adds Kafka/MongoDB CQRS. Each exposes `make demo-compensation` (payment decline), `make demo-reject-account`, `make demo-reject-kitchen`, `make demo-delivery-retry`, and `make demo-delivery`. See each README for fresh-project guidance when upgrading old persisted workflows.

### Event Sourcing with reliable messaging

Event Sourcing is an architectural pattern, not a particular library. All PostgreSQL Event Sourcing labs use Python `eventsourcing`. Lab 4 also has a custom MongoDB adapter reusing its domain and mapper. The Saga labs preserve explicit typed business commands and the `process()` / `apply()` teaching model, while the framework supplies aggregate mutation, event serialization, PostgreSQL persistence, repository replay and snapshots. A recorder extension atomically persists native events, Inbox and Outbox in the same database transaction. An expected-version check protects eventless replies as well as ordinary commands. Broker publication is at least once.

| Concept | Native PostgreSQL | Saga inspection views | MongoDB Event Store (Lab 4) |
|---|---|---|---|
| Aggregate identity | `originator_id` | `aggregate_id` (logical key) | `_id` |
| Event version | `originator_version` | `version` | `events[].version` |
| Event type | `topic` (Python class path) | `event_type` (business fact) | `events[].topic` |
| Event data | `state` (serialized bytes) | `payload` (decoded JSON) | `events[].state` |

In Labs 5–7 the authoritative tables are `labapplication_events` and `labapplication_snapshots`; `events` and `aggregate_heads` are read-only views. The standalone Orders lab uses `orderapplication_events` and `orderapplication_snapshots`. `originator_id` is the aggregate identity, distinct from an individual `event_id`, message ID or correlation ID. Run `make inspect-snapshots` after the Saga happy path. `make test-postgres` uses a disposable database for a real transactional rollback test.

MongoDB plays two different roles: in Lab 4 it is an authoritative Event Store; in CQRS it holds only derived state. Lab 7 separates the clean `order_history` view, `aggregate_snapshots`, `projection_metadata` and `projection_checkpoints` in a single-node replica set. A local MongoDB transaction protects the live updates; the snapshots are periodic and are built by the query handler, not sent by producers. The CQRS lab supports two independent optional tokens: `event_id` checks one Integration Event (read-your-writes), while `saga_token` checks the terminal marker and every executed Saga step, including compensations. Both scalar tokens are returned by CreateOrder and initially share the OrderCreated Event ID, also used as the Saga correlation ID; the Query Service checks the terminal marker locally, without polling the orchestrator. Supplying both requires all requested IDs; omitting both leaves the view eventually consistent. Saga completion is independent of projection catch-up (`make demo-consistency-token`, `make demo-saga-consistency-token`). Its offline checkpoint rebuild restores query-side snapshots and replays the Kafka tail (`make demo-snapshot-rebuild`). The [GraphQL capstone](../external-api-patterns/graphql-saga-cqrs/) reuses that backend and token contract.

**Upgrade:** the older explicit SQL Saga stores are not schema-compatible. Start a fresh Compose project or back up and reset disposable volumes before the new labs; no automatic migration is provided.

## How the examples fit together

**Labs 1-2: Event streaming, CDC and message integration.** The first example covers keyed Kafka messages, partition ownership, offsets and replay. The second compares raw PostgreSQL row changes with explicit Outbox business facts and follows an Integration Event through Debezium, Kafka, the RabbitMQ bridge and the SQLite Audit Inbox. These examples **do not implement Event Sourcing**.

**Lab 3: Traditional persistence.** The aggregate applies business rules while SQL tables retain the **latest current state**. A stale expected version fails with HTTP **409**, preventing lost updates.

**Lab 4: Event-Sourced persistence.** Use the *same kind of Order operations*, but reconstruct state from events instead of loading current-state rows. Run the same API on PostgreSQL and MongoDB, compare snapshots, historical reads, expected-version conflicts and idempotent commands. An optional standalone comparison isolates the SQL Inbox and MongoDB embedded-marker patterns.

**Lab 5: Event-Sourced Saga Choreography.** Four independent services—Order, Accounting, Kitchen and Delivery—subscribe to integration events and trigger local commands on their own Event-Sourced Aggregates. No central Saga Orchestrator exists. `make demo-happy`, `make demo-compensation`, `make demo-duplicate` and `make demo-recovery` demonstrate distributed coordination, compensation, deduplication and durable queues.

**Lab 6: Event-sourced Saga Orchestration.** Five services, each with an independent PostgreSQL Event Store: Order, Accounting, Kitchen, Delivery and Saga Orchestrator. RabbitMQ carries commands and replies; **dedicated participant Saga handlers translate broker requests into typed local Aggregate commands**, while event-sourced Saga events and local Outbox/Inbox records enable recovery and safe duplicate deliveries. **`make demo-reply-pseudo-event`** adds Richardson's optional slide-28 technique: Accounting records `SagaReplyRequestedEvent` in its own Event Store and a restartable event subscriber publishes the reply; normal demos keep the Transactional Outbox. The pure domain decisions and recorder extension make the course slides' `process()`/`apply()` mechanics and local transaction boundary visible.

**Lab 7: Event-Sourced Order History Service (CQRS, Kafka and MongoDB).** This includes the full Lab 6 orchestration workflow, including retriable Delivery creation, and adds an external Order History Service with **its own MongoDB**, receiving business Integration Events from a **Kafka topic** via a reliable RabbitMQ-to-Kafka bridge. Compare `/find-order/{id}/composition` (four live HTTP calls per request) with `/find-order/{id}/cqrs` (local MongoDB view and metadata, no source HTTP calls). MongoDB stores the denormalized current order view, not an event history. `make demo-outage` illustrates API Composition's availability problem. `make rebuild-projection` resets the **Kafka consumer group's offsets** to the earliest retained records and reconstructs MongoDB. No circuit breaker is implemented; those mitigations were covered earlier.

## Architecture: Kafka and CDC integration

```mermaid
flowchart LR
    Producer[Python Kafka Producer] -->|key orderId| Topic[(Kafka orders.events)]
    Topic --> GroupA[Worker group]
    Topic --> GroupB[Independent replay group]
    GroupA --> Worker1[Worker 1]
    GroupA --> Worker2[Worker 2]
```

The Kafka example demonstrates that a partition is assigned to **at most one active member of a group at a time**, while a different group can read its own offsets independently. Topic retention determines how much history is available for replay.

```mermaid
flowchart LR
    API[Order API] --> DB[(PostgreSQL orders and outbox_events)]
    DB --> WAL[WAL and logical decoding]
    WAL --> Raw[Debezium raw CDC]
    WAL --> Router[Debezium Outbox Event Router]
    Raw --> KRaw[(Kafka raw CDC topic)]
    Router --> KEvt[(Kafka integration topic)]
    KEvt --> Bridge[Kafka to RabbitMQ bridge]
    Bridge --> Exchange[RabbitMQ topic exchange]
    Exchange --> Queue[Audit queue]
    Queue --> Inbox[SQLite Audit Inbox]
    Queue -.-> DLQ[Dead-letter queue]
```

The CDC example uses **two connectors**, one for `orders` raw changes and one for `outbox_events` with Debezium's Event Router. Only the selected **Integration Event** stream is forwarded to RabbitMQ. MongoDB is **not** a consumer in this lab.

## Architecture: Aggregate-Only versus Event-Sourced Orders

```mermaid
flowchart TB
    subgraph Traditional[Aggregate-Only]
        D1[Order Aggregate] --> R1[Repository and Unit of Work]
        R1 --> S1[(PostgreSQL current state)]
    end
    subgraph Sourcing[Event-Sourced Orders]
        D2[Order Aggregate] --> R2[OrderStore adapter]
        R2 --> S2[(PostgreSQL append-only Event Store)]
        S2 --> Replay[Historical replay and snapshots]
        S2 -.-> Projection[Derived SQL projection]
    end
```

The **Aggregate-Only** approach overwrites current state (with optimistic concurrency protection). The **Event-Sourced** approach appends accepted events and reconstructs the current state from their versioned history. The two demos enforce comparable business invariants; their storage models differ.

The main API in lab 4 stores message IDs with business events, and MongoDB also records embedded markers in the same conditional update. The optional storage-level exercise illustrates a unique SQL Inbox marker and event append in **one local SQL transaction**, versus a single-document MongoDB write. Neither backend claims globally exactly-once message delivery.

## Key architectural distinctions

- **Kafka topics versus RabbitMQ topic exchanges:** Kafka records are partitioned, retained and replayable by offset. RabbitMQ exchanges route messages to queues using bindings and routing keys.
- **Kafka offsets versus PostgreSQL replication slots:** group offsets track progress in Kafka partitions; replication slots keep required database WAL positions. Neither is a business transaction ID.
- **Raw CDC versus Integration Events:** an SQL `UPDATE` produces a row-change event; it is **not automatically** an `OrderApproved` business fact. The Outbox records selected business intent.
- **Outbox/Inbox versus Event Sourcing:** atomic Outbox recording and consumer deduplication improve messaging reliability. Event Sourcing instead makes **domain-event history** authoritative for the aggregate state.
- **Expected-version checks versus idempotency:** version checks detect concurrent writes to an aggregate. Persistent message IDs suppress duplicate effects from repeated deliveries. These are distinct safeguards.
- **Snapshots and projections:** snapshots optimize event replay; projections are derived query models, not replacements for the authoritative Event Store.
- **NoSQL scope:** MongoDB is an authoritative bounded-document Event Store in lab 4, and a derived **Order History read model** in lab 7. These are different roles. The separate Kafka/CDC stack does not use MongoDB.

## Getting started

Prerequisites: **Docker Compose**, `make`, `curl` and Python 3 (for selected host-side scripts). Kafka/Debezium need more RAM and initial startup time than the basic FastAPI examples. Each directory has its own ports and setup instructions.

Clone the main repository:

```bash
git clone https://github.com/saverioieva/information-systems-design-big-data-examples.git
cd information-systems-design-big-data-examples/event-driven-architecture
```

### Lab 1 - Kafka Fundamentals

```bash
cd kafka-fundamentals
make up
make partitions
make produce COUNT=12
make replay LIMIT=12
make down
```

Kafka UI: <http://localhost:8085>. Open **Topics → orders.events** and **Consumer Groups** to inspect messages, partitions and offsets.

To inspect partition ownership, start two `make worker` processes in separate terminals and publish records from a third terminal. Inspect `make groups` and `make partitions`; terminate workers with Ctrl+C.

### Lab 2 - CDC with Debezium, Kafka and RabbitMQ

```bash
cd ../cdc-debezium-rabbitmq
make up
make register
make status
make create
make raw COUNT=1
make integration COUNT=1
make audit
```

Kafka UI: <http://localhost:8086>. Inspect both `cdc_orders.public.orders` and `orders.integration`, then open **Kafka Connect** to view connector status after registration.

Then create a direct SQL change with `make db-update` (raw CDC only), and optionally the failure path with `make poison` and `make dlq`. `make register` waits for Kafka Connect and should report both tasks as `RUNNING`. Follow the [step-by-step CDC walkthrough](cdc-debezium-rabbitmq/README.md#guided-walkthrough) for GUI inspection, the API approval comparison and cleanup. Run `make down` before starting the next lab.

### Lab 3 - Aggregate-Only Order Service

```bash
cd ../aggregate-only
make up
make demo
make inspect
make down
```

The script creates an Order, mutates current-state rows, attempts a stale expected-version write, and shows the resulting **409 Conflict**.

### Lab 4 - Event-Sourced Orders: PostgreSQL vs MongoDB

```bash
cd ../event-sourced-orders
make up
make demo
make inspect
make inspect-snapshots
make inspect-mongo
make demo-idempotency
# Optional textbook Inbox comparison:
make idempotency-all
make down
```

Run the same commands in [PostgreSQL Swagger](http://localhost:8102/docs) and [MongoDB Swagger](http://localhost:8103/docs), and inspect the corresponding authoritative event streams in [Adminer](http://localhost:8182) and [Mongo Express](http://localhost:8186). The [guided lab README](event-sourced-orders/README.md) walks through creation, appends, replay, snapshots, version conflicts and repeated message IDs. The two instances have independent data and UUIDs. The optional [Inbox exercise](event-sourced-orders/IDEMPOTENCY_POSTGRES_MONGODB.md) uses separate demo data to focus on atomicity boundaries.

### Lab 5 - Event-Sourced Saga Choreography

```bash
cd ../event-sourced-saga-choreography
make up
make demo-happy
make demo-compensation
make demo-duplicate
make demo-delivery-retry
make demo-delivery
make down
```

Adminer: <http://localhost:8185> (PostgreSQL, `demo`/`demo`, database `events`, server `order-db`, `accounting-db`, `kitchen-db` or `delivery-db`). RabbitMQ Management: <http://localhost:15685> (`lab`/`lab`). No orchestrator exists. See the [guided README](event-sourced-saga-choreography/README.md) for per-event triggers and SQL tables.

### Lab 6 - Event-Sourced Saga Orchestration

```bash
cd ../event-sourced-saga-orchestration
make up
make demo-happy
make demo-compensation
make inspect-saga
make demo-delivery-retry
make demo-delivery
make down
```

### Lab 7 - Order History Service (Kafka + MongoDB CQRS)

**Upgrade:** if you ran the earlier embedded-document version, run `make reset` from Lab 7 before `make up`. This deletes all volumes of that lab. No migration is provided; reset the GraphQL capstone separately if used.

```bash
cd ../event-sourced-cqrs-query-service
make up
make demo-comparison
make demo-delivery-retry
make demo-delivery
make demo-outage
make rebuild-projection
make demo-consistency-token
make demo-saga-consistency-token
make demo-snapshot-rebuild
make test-mongo
make down
```

The **Order History Service** is externally available at <http://localhost:8215/docs>. It owns an independent **MongoDB read model**; the command-side services have five PostgreSQL Event Stores (including Delivery and Saga). Kafka UI is at <http://localhost:8087>, Adminer at <http://localhost:8184>, and Mongo Express at <http://localhost:8187>. Follow the [guided CQRS walkthrough](event-sourced-cqrs-query-service/README.md#browse-the-cqrs-read-model-using-mongo-express) to inspect the same order across the source Event Stores, Kafka and the MongoDB projection. The demo compares four live internal HTTP calls with a local snapshot-consistent MongoDB query of view and metadata. MongoDB stores the materialized state, while original events remain in the source Event Stores and Integration Events are available in Kafka. Delivery Swagger is at <http://localhost:8216/docs>; run `make demo-delivery` to see the delivery stream and projection evolve. Run Labs 6 and 7 separately because their Order, Accounting, Kitchen and Orchestrator host ports overlap. Lab 5 is also standalone and has its own ports.

## What to observe

1. Kafka ordering and offsets are **per partition**, while independent consumer groups have separate progress.
2. The CDC pipeline carries **raw database changes** separately from explicit **business Integration Events**.
3. The bridge and subscriber illustrate **at-least-once delivery**, publisher confirmation and durable Inbox deduplication.
4. Aggregate-Only stores the latest `orders` / `order_line_items` state with a numeric version.
5. Event-Sourced Orders stores **versioned append-only events**; snapshots and the SQL projection are derived artifacts.
6. PostgreSQL and MongoDB implement idempotency through **different local atomicity boundaries**.
7. **Saga Choreography** distributes workflow decisions among event handlers; **Saga Orchestration** records workflow state in a separate Event-Sourced Saga Orchestrator.
8. The external Order History Service uses **Kafka event streaming** to project a MongoDB read model while RabbitMQ still coordinates the Saga.

## Hexagonal Architecture: Domain, Application, Ports and Adapters

| Lab | Domain / Application | Port and outbound adapter | Inbound entry point |
|---|---|---|---|
| Kafka Fundamentals | `app/domain/`, `app/application/` | `app/ports/event_bus.py`, `app/adapters/outbound/kafka_producer.py` | `app/main.py` CLI |
| CDC / Debezium | `app/order/domain/`, `app/order/application/`, `app/bridge/application/` | `app/order/ports/storage.py`, `app/order/adapters/outbound/postgres_store.py`, bridge publisher port and RabbitMQ adapter | FastAPI plus Kafka bridge and Audit consumer |
| Aggregate-Only | `app/domain/`, `app/application/` | Repository / Unit of Work ports and SQLAlchemy adapters | FastAPI adapter in `app/adapters/inbound/` |
| Event-Sourced Orders | `app/domain/`, `app/application/` | `OrderStore` with framework/PostgreSQL and custom MongoDB adapters; optional MessageInbox port | Same FastAPI adapter for both backends; integrated and supplementary idempotency exercises |
| Saga Choreography | Service-owned `app/<service>/domain.py` and `adapters/`; common execution in `app/shared/application.py` | Four independent `eventsourcing` PostgreSQL Event Stores with transactional Inbox/Outbox recorder extension in `app/shared/storage.py`; RabbitMQ adapter | FastAPI and integration-event handlers; no central orchestrator |
| Saga Orchestration | Service-owned domains and adapters; `app/orchestrator/application.py` | Five independent `eventsourcing` PostgreSQL Event Stores with transactional Inbox/Outbox recorder extension | FastAPI, Saga commands and reply consumers |
| CQRS Order History | Orchestrated write side plus projection logic in `app/query/projection_rules.py` | Same framework-backed write-side stores; Kafka bridge and MongoDB read model with query-side aggregate snapshots | Comparison and History HTTP query APIs |

**Pragmatic exception:** the PostgreSQL Event Sourcing labs use the Python `eventsourcing` framework. Lab 4 uses its aggregate base class and event decorator; Labs 5–7 wrap explicit business decisions and reducers in a framework aggregate (`app/shared/es_model.py`), with a recorder extension for atomic Inbox/Outbox writes. Lab 7 also uses framework aggregate snapshots on the query side (`app/query/projection_snapshot.py`). The domain and infrastructure boundaries are documented in the individual lab READMEs.

## Scope, verification and cleanup

These are **teaching demonstrations, not production-ready service templates**. Local credentials, single-node infrastructure, selected failure paths, intentionally simple monitoring, and limited transaction boundaries are deliberate. Run `make test` in each lab to execute its available local tests; Event-Sourced Orders also has `make test-integration` for PostgreSQL-backed checks.

The source and Docker Compose configurations are intended to be runnable, but full end-to-end behavior still needs verification in an actual Docker environment. The new Saga and CQRS labs include unit tests (`make test`), and each README lists the expected results. Every stack has `make down`; `make reset` additionally **deletes persistent volumes**.

## Related Chapter 4 laboratory

[DDD Aggregates and Domain Events](../microservices-coordination-and-orchestration/ddd-aggregates/) demonstrates Aggregate Roots, local business invariants, Repository, Unit of Work and the relation between domain facts and Outbox intents. It stays **in Chapter 4**. Chapter 5 proceeds from **event transport and CDC** to **Event Sourcing as an alternative persistence model**.

## Source layout

Each example uses `app/` for application code. Single-component examples keep their existing domain/application/ports/adapters packages; distributed examples separate service-owned code under `app/<service>/`. Common technical adapters live in `app/shared/` where appropriate. Tests and demonstration scripts remain separate.
