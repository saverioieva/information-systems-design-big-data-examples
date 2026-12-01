# Event-Sourced Saga + Kafka + MongoDB Order History Service (CQRS)

This laboratory extends [Event-Sourced Saga Orchestration](../event-sourced-saga-orchestration/) **without changing its business workflow**. Order, Accounting, Kitchen, Delivery and the Saga Orchestrator each own an independent PostgreSQL Event Store. Payment authorization is the pivot; the Saga completes only after the retriable creation of Delivery. A separate external, query-only Order History Service owns MongoDB. Kafka streams business Integration Events into its projection; RabbitMQ continues to handle Saga commands and replies.

The use case is the **same `findOrder(orderId)` query**, implemented in two ways:

1. **API Composition**: the external History Service calls the internal Order, Accounting, Kitchen and Delivery REST APIs **on every request**. Those calls are affected by network latency, timeouts, partial outages and mixed-time snapshots; we recap circuit breakers and other mitigation approaches rather than reimplementing them.
2. **CQRS**: the History Service reads **one MongoDB document**, asynchronously materialized from Kafka events. It is independent of source-service availability at query time, but may lag behind the authoritative events.

The MongoDB projection stores **current query state**, not an event log. This is a simplified Order History Service inspired by the query-only service discussed in *Microservices Patterns* (Richardson): its sources are Order, Accounting, Kitchen and Delivery. The Saga Orchestrator owns its own stream but does not publish query-side Integration Events.

**CQRS does not require Event Sourcing, Kafka, MongoDB, or physically separate databases.** Those are deliberate design choices here to connect the chapter's Event Sourcing, event streaming, NoSQL and cross-service query topics.

## Persistence implementation: Event Store vs. read model

The explicit Event Store in [`lab/storage.py`](lab/storage.py) uses `psycopg`, not the Python `eventsourcing` library. This makes the transaction boundary visible: `execute()` locks the aggregate head (`SELECT ... FOR UPDATE`), checks the Inbox for a repeated message ID, replays the stream with `evolve()`, evaluates the local command, and commits new events, the stream-head version, applicable Inbox records and Outbox intents together. Publishing to RabbitMQ happens separately; duplicate deliveries are possible. The store uses a unique `(aggregate_id, version)` constraint and does not implement the snapshot mechanism from the earlier Order lab.

The `events.aggregate_id` and `events.version` columns correspond to `originator_id` and `originator_version` in the [framework-based Event-Sourced Orders lab](../event-sourced-orders/). Likewise, `event_type` and `payload` correspond conceptually to the framework's `topic` and `state`, but use a different physical encoding. `event_id` identifies a stored event; `inbox.message_id` identifies an incoming message. See the [chapter-wide comparison](../README.md#event-sourcing-framework-based-vs-explicit-implementation).

MongoDB here is not an alternative Event Store. The projection consumer materializes current order, payment, kitchen and delivery state from Kafka Integration Events. Its source versions, message IDs and revision are projection metadata, not an authoritative domain event history. This differs from the custom MongoDB Event Store in the standalone Order lab, which stores the aggregate event stream and snapshots.

## Architecture: five PostgreSQL Event Stores plus one MongoDB read model

```mermaid
flowchart TB
    Client[Client] --> History[External Order History Service]
    History -->|Composition: HTTP fan-out| Order[Order Service]
    History -->|Composition: HTTP fan-out| Accounting[Accounting Service]
    History -->|Composition: HTTP fan-out| Kitchen[Kitchen Service]
    History -->|Composition: HTTP fan-out| Delivery[Delivery Service]
    History -->|CQRS: local document read| Mongo[(MongoDB: order_history)]
    Order --> OP[(Order PostgreSQL Event Store)]
    Accounting --> AP[(Accounting PostgreSQL Event Store)]
    Kitchen --> KP[(Kitchen PostgreSQL Event Store)]
    Delivery --> DP[(Delivery PostgreSQL Event Store)]
    Saga[Saga Orchestrator] --> SP[(Saga PostgreSQL Event Store)]
    Rabbit{{RabbitMQ: commands and replies}}
    Order <-->|Saga messages| Rabbit
    Accounting <-->|Saga messages| Rabbit
    Kitchen <-->|Saga messages| Rabbit
    Saga <-->|Saga messages| Rabbit
    Order -.->|local Integration Outbox| Rabbit
    Accounting -.->|local Integration Outbox| Rabbit
    Kitchen -.->|local Integration Outbox| Rabbit
    Rabbit <-->|Saga commands and replies| Delivery
    Delivery -.->|local Integration Outbox| Rabbit
    Rabbit -->|durable integration queue| Bridge[RabbitMQ-to-Kafka Bridge]
    Bridge -->|key = order_id| Kafka[(Kafka: orders.integration)]
    Kafka -->|group = order-history-view| History
```

There are **six physically separate databases**: five PostgreSQL instances with authoritative event streams and a sixth database of a different type, MongoDB, owned exclusively by the History Service. MongoDB contains **derived read documents**, not an authoritative Event Store. No service reads another service's database.

### Why use RabbitMQ and Kafka together?

- **RabbitMQ** retains the preceding **Saga Orchestration** of durable **commands and replies** (not choreography).
- Every participant appends its domain events and its outgoing Integration Event into the **same local PostgreSQL transaction** (Outbox pattern).
- The existing Outbox relays publish those selected notifications to RabbitMQ. A **durable bridge queue** receives only `integration.#` messages; the bridge publishes each record to Kafka with **`key=order_id`** and acknowledges RabbitMQ **only after Kafka delivery confirmation**.
- **Kafka** retains records in the `orders.integration` topic (3 partitions). The History Service is a separate consumer group, `order-history-view`, and explicitly commits partition offsets **only after the MongoDB projection update succeeds**.
- Crash/retry can still cause **duplicate Kafka records**: the History projection uses message IDs to ignore duplicates and per-source stream versions to reject stale **state** updates, atomically inside the same MongoDB order document. Producer idempotence alone does not provide end-to-end exactly-once semantics.

The bridge demonstrates incremental integration of a new event-streaming platform into an existing RabbitMQ-based system, without changing the source services to publish to Kafka directly. Debezium and Transaction Log Tailing are valid alternatives, explored separately in the CDC lab; neither the bridge nor Kafka is required by CQRS.

A Kafka **partition offset** is not an Event Store Aggregate **version**. Kafka records are keyed by `order_id`, so the same order's integration notifications normally share one partition (while source services retain independent versions). This preserves **Kafka arrival order** for that key, not a globally transactional order of cross-service business facts.

## Saga command boundary (same as the preceding lab)

The five event-sourced services use the **same separated participant architecture** as the [Saga Orchestration lab](../event-sourced-saga-orchestration/):

```mermaid
flowchart LR
    SO[Saga Orchestrator] -->|Saga command| R{{RabbitMQ}}
    R --> SH[Participant Saga handlers]
    SH -->|typed local command| AS[AggregateApplicationService]
    AS -->|process command| D[Own Domain Aggregate]
    D -->|business events| AS
    AS -->|events + Inbox + reply Outbox| PG[(Local PostgreSQL Event Store)]
    PG -->|Outbox relay reply| R
    PG -.->|Integration Event via Outbox| K[Kafka bridge and Order History]
```

`lab/saga_handlers.py` converts incoming requests such as `command.account.authorize` into domain objects such as `AuthorizeAccount`. `lab/domain.py` defines **pure `process(command, state)`** decisions and `apply(role, state, event)` replay, with no RabbitMQ knowledge. `lab/application.py` coordinates Event Store persistence and the Outbox reply message; `lab/orchestration.py` owns the Saga state machine and chooses the next command. **Kafka consumers and MongoDB projection handlers are separate read-side concerns**, not participant Saga handlers: they consume *Integration Events* to update query documents and never issue commands to authoritative Aggregates.

The business workflow and Saga message contracts are identical to the standalone Orchestration lab. Only the external Kafka/MongoDB read side is added here. Delivery creation is a retriable Saga step; starting and completing delivery are independent local transactions.

**Participant replies use the same Outbox-only strategy as the separate Orchestration lab:** the authoritative participant `events` table contains `AccountValidated`, `AccountAuthorized`, `TicketCreated`, `TicketApproved` and similar domain events; reply envelopes (`reply.*`) are stored in `outbox`, not as `SagaReplyRequested` pseudo-events. The latter technique is a valid alternative discussed in the lecture slides, but not implemented here. The CQRS Kafka bridge publishes **integration events**, not Saga reply messages.

## Create Order workflow and transaction types

All three Event-Sourced Saga labs use the same business workflow. **Successful payment authorization is the pivot**, not order approval. Before it, a business rejection can trigger backward recovery; after it, the remaining operations must finish through forward recovery. The demo uses `CancelOrder` for the FTGO-style Reject Order compensation.

| Step | Service | Transaction type | Local domain event (success) | Compensation / failure outcome |
|---|---|---|---|---|
| Create order | Order | Compensatable | `OrderCreated` | `CancelOrder` → `OrderCancelled` |
| Validate account | Accounting | Validation before pivot | `AccountValidated` | Invalid account → cancel order |
| Create ticket | Kitchen | Compensatable | `TicketCreated` | `RejectTicket` → `TicketRejected` if payment is declined |
| **Authorize payment** | **Accounting** | **Pivot** | `AccountAuthorized` | If declined, reject ticket, then cancel order |
| Approve ticket | Kitchen | Retriable | `TicketApproved` | Retry technical failure |
| Approve order | Order | Retriable | `OrderApproved` | Retry technical failure |
| Create delivery | Delivery | Retriable | `DeliveryCreated` | Retry technical failure |

Account validation is intentionally modeled inside Accounting rather than introducing a separate Consumer Service. It records a per-order validation decision; it does not change a real customer account or reserve money. Authorization is also simulated. `reject_account`, `reject_kitchen`, and `reject_payment` are deterministic teaching flags, not production inputs. Creating a ticket reserves the ticket in `CREATED`; approving it is a separate operation. Rejection at ticket creation records `TicketCreationFailed`, rather than creating a usable ticket. A declined authorization records `AccountAuthorizationFailed`; there is no successful authorization to void.

After successful authorization no ordinary business rejection is modeled in the remaining steps. A temporarily unavailable service is recovered through durable messages and retry/redelivery, not by rolling back the authorized payment. This is a simplified implementation of the retriable-transaction assumption: permanent technical failures still require operational intervention. It does not implement a production retry scheduler, bounded exponential backoff or a dead-letter workflow.

### Delivery lifecycle is local after creation

Only `CreateDelivery` is part of the create-order workflow. The following commands are **independent local transactions**, not Saga steps:

| Command | Domain event | Resulting state |
|---|---|---|
| `CreateDelivery` | `DeliveryCreated` | `CREATED` |
| `StartDelivery` | `DeliveryStarted` | `STARTED` |
| `CompleteDelivery` | `DeliveryCompleted` | `COMPLETED` |

The delivery ID is the order UUID in this lab. An existing delivery is not created again; repeating an already satisfied transition does not append another event. Completing before starting returns HTTP 409. An unsuccessful create-order workflow never creates a delivery.

## Run the demo

Requirements: Docker Compose v2, `make`, and enough RAM for **five PostgreSQL containers, MongoDB, Kafka and RabbitMQ**. Stop the previous Saga lab first because host ports overlap.

```bash
make up
make demo-comparison
make demo-compensation
make demo-reject-account
make demo-reject-kitchen
make demo-delivery-retry
make demo-delivery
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
GET /find-order/{order_id}/composition   # live 4-service HTTP composition
GET /find-order/{order_id}/cqrs          # local MongoDB projection
```

`make demo-comparison` creates an Order, waits for Saga completion and the Kafka-driven MongoDB projection, then calls both `findOrder` strategies **for the same order**. Responses include Order, payment, Kitchen and Delivery status. Timings are observations, **not a benchmark**.

### Updating from the previous workflow

The new workflow changes the event vocabulary, durable RabbitMQ routing and persisted Saga state. It is not a data migration for older runs. Use a fresh lab project for the revised exercises. To keep your old volumes, first run `make down` using the previous project name, then export a new `COMPOSE_PROJECT_NAME` (for example `saga-orchestration-aligned`, `saga-choreography-aligned`, or `cqrs-aligned`) in the same shell before running any Make targets. Alternatively, if the previous data is disposable, run `make reset` **once** before `make up`. `make reset` deletes the project's persisted database and broker volumes. Do not mix old pending messages or offsets with the new workflow.
For ordinary source-only updates, `make up` rebuilds the service images and comparison targets rebuild the tools-profile `demo` image (`--build`). If needed, use `docker compose build demo`. Rebuilding images alone does not migrate old event streams or pending messages.

Use **Kafbat Kafka UI** at **<http://localhost:8087>** to inspect `orders.integration`, its three partitions, keyed records, the `order-history-view` group and lag. RabbitMQ Management remains at **<http://localhost:15683>** (`lab` / `lab`). The source-service Swagger ports are `8211` (Order), `8212` (Accounting), `8213` (Kitchen), `8214` (Orchestrator), and `8216` (Delivery).

### Web interfaces

The database and messaging inspection UIs start automatically with `make up`. No additional Compose commands are required.

| Interface | URL | What to inspect |
|---|---|---|
| Delivery Swagger UI | <http://localhost:8216/docs> | Delivery creation status, start and complete |
| Order History Swagger UI | <http://localhost:8215/docs> | Live composition and CQRS query |
| Adminer | <http://localhost:8184> | Five authoritative PostgreSQL Event Stores (`demo` / `demo`, database `events`) |
| Mongo Express | <http://localhost:8187> | Derived MongoDB read model (`order_history.order_history`), no web login |
| Kafka UI | <http://localhost:8087> | Integration Events, partitions and consumer offsets |
| RabbitMQ Management | <http://localhost:15683> | Saga commands/replies and integration routes (`lab` / `lab`) |

See the guided inspection below for the database and collection names and how to compare the same Order ID across the interfaces. All exposed ports are bound to localhost.

## Guided demo: observe the write side and the read side

Run `make demo-comparison` and copy the new Order UUID printed by the script. Alternatively create an order manually in Order Swagger (`POST /orders`, Try it out, Execute):

```json
{
  "consumer_id": "consumer-101",
  "restaurant_id": "restaurant-4",
  "items": [
    {"menu_item_id": "pizza", "name": "Pizza", "price": 14.0, "quantity": 1},
    {"menu_item_id": "water", "name": "Water", "price": 2.0, "quantity": 2}
  ],
  "reject_account": false,
  "reject_kitchen": false,
  "reject_payment": false
}
```

The initial status is `PENDING`. Query Saga Swagger `GET /sagas/{order_id}` until `COMPLETED`. The successful workflow crosses the pivot (`pivot_passed: true`) and completes only after `DeliveryCreated`. Expected source states in the normal Outbox mode:

| Service | Final state | Domain events | Version |
|---|---|---|---:|
| Order | `APPROVED` | `OrderCreated`, `OrderApproved` | 2 |
| Accounting | `AUTHORIZED` | `AccountValidated`, `AccountAuthorized` | 2 |
| Kitchen | `APPROVED` | `TicketCreated`, `TicketApproved` | 2 |
| Delivery | `CREATED` | `DeliveryCreated` | 1 |
| Saga Orchestrator | `COMPLETED` | `SagaOrchestratorCreated`, six requests, six replies, `SagaCompleted` | 14 |

### Browse the five PostgreSQL Event Stores using Adminer

Open <http://localhost:8184>, select PostgreSQL, server `order-db`, `accounting-db`, `kitchen-db`, `delivery-db` or `saga-db`, database `events`, user/password `demo` / `demo`. Inspect the `events` table using the following SQL (the Saga stream ID is `saga:<ORDER_ID>`):

```sql
SELECT aggregate_id, version, event_type, payload, occurred_at
FROM events
WHERE aggregate_id = '<ORDER_ID>'
ORDER BY version;

SELECT aggregate_id, aggregate_type, version FROM aggregate_heads;
SELECT message_id, processed_at FROM inbox ORDER BY processed_at DESC LIMIT 20;
SELECT routing_key, payload, published_at FROM outbox
ORDER BY outbox_id DESC LIMIT 30;
```

The participant Integration Events are stored in their Outboxes, then published to RabbitMQ and forwarded by the bridge. In Kafka UI (<http://localhost:8087>), select topic `orders.integration`, open Messages, and filter by the UUID key. Observe the business facts, source versions and offsets. These are Integration Events, not Saga commands or the orchestrator's events.

### Browse the CQRS read model using Mongo Express

Open <http://localhost:8187>, choose database `order_history` and collection `order_history`. Find the document with `_id` equal to your order UUID. Wait for catch-up and refresh; the current-state document should show:

```json
{
  "order_status": "APPROVED",
  "payment_status": "AUTHORIZED",
  "kitchen_status": "APPROVED",
  "delivery_status": "CREATED",
  "source_versions": {"order": 2, "accounting": 2, "kitchen": 2, "delivery": 1}
}
```

The document also contains the denormalized `consumer_id`, `restaurant_id`, `total`, deduplication IDs, revision and update time. It does not contain a timeline. In History Swagger (<http://localhost:8215/docs>), execute both `GET /find-order/{order_id}/composition` and `GET /find-order/{order_id}/cqrs` with the same UUID. The live strategy calls the four business services; the CQRS strategy reads a single MongoDB document. Compare their business fields and `queried_services`, not just latency.

## Backward recovery versus forward recovery

The three failure scenarios use the same workflow as the standalone Orchestration lab. They all create new UUIDs and the Saga ends `COMPENSATED` with `pivot_passed: false`.

| Demo / input | Accounting | Kitchen | Order | Delivery |
|---|---|---|---|---|
| `make demo-reject-account` / `reject_account: true` | `INVALID` | Not created | `CANCELLED` | Not created |
| `make demo-reject-kitchen` / `reject_kitchen: true` | `VALIDATED` | `REJECTED` | `CANCELLED` | Not created |
| `make demo-compensation` / `reject_payment: true` | `DECLINED` | `REJECTED` | `CANCELLED` | Not created |

The last scenario exercises compensation of **two earlier local transactions**: the pending ticket and the pending order. No `AccountAuthorized` event is persisted on a declined payment.

For a post-pivot technical outage, run `make demo-delivery-retry`. It stops Delivery, creates an order, proves the Saga is `RUNNING / CREATING_DELIVERY` while Accounting, Kitchen and Order are successful, then restarts Delivery and verifies exactly one `DeliveryCreated` and `SagaCompleted`. The command is durable in `es.saga.delivery`; the broker redelivers if processing fails. MongoDB can temporarily show `APPROVED` order and `NOT_STARTED` delivery, since the read side is asynchronous and the Saga is not complete. Refresh the projection after recovery. No compensating action is triggered after the pivot.

## Delivery workflow: from creation to completion

After `make demo-comparison`, use the successful UUID in Delivery Swagger (<http://localhost:8216/docs>):

1. `GET /deliveries/{order_id}` returns `CREATED`, version 1.
2. `POST /deliveries/{order_id}/start` returns `STARTED`, version 2.
3. `POST /deliveries/{order_id}/complete` returns `COMPLETED`, version 3.
4. Retry a successful transition and inspect `GET /events/{order_id}`: only `DeliveryCreated`, `DeliveryStarted`, and `DeliveryCompleted` exist.
5. In Kafka UI inspect `integration.delivery.created`, `integration.delivery.started`, and `integration.delivery.completed`, keyed by the UUID.
6. In Mongo Express refresh the same document. `delivery_status` becomes `COMPLETED`, `source_versions.delivery` becomes 3. Other business fields are unchanged; there is no event timeline in MongoDB.
7. In History Swagger compare both query strategies. In Saga Swagger confirm that the original Saga is still `COMPLETED`, version 14. The two later delivery commands do not call the orchestrator.

Run `make demo-delivery` for the automated version, including the projection checks.

## Live API Composition versus the CQRS read model

```mermaid
sequenceDiagram
    participant Client
    participant H as Order History Service
    participant O as Order API
    participant A as Accounting API
    participant K as Kitchen API
    participant D as Delivery API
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
    and
        H->>D: GET /internal/deliveries/id
        D-->>H: Delivery state
    end
    H-->>Client: Join four live responses
    Client->>H: findOrder(id) / cqrs
    H->>Mongo: findOne(_id = orderId)
    Mongo-->>H: Precomputed order view
    H-->>Client: One local document result
```

Each composition HTTP call has a bounded **1.5-second timeout**. It returns HTTP **503** if an internal dependency is unavailable, and does **not** implement circuit breakers, retries or a distributed consistent snapshot. Those are already covered in previous labs and can be recapped briefly.

```bash
make demo-outage
```

The demo stops Kitchen after materializing the order. **API Composition fails with 503**; the MongoDB CQRS query still returns its **last projected view**. That is a useful availability trade-off, **not proof of up-to-the-moment consistency**.

## Event-stream-driven materialized projection

```mermaid
sequenceDiagram
    participant Src as Order / Accounting / Kitchen / Delivery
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

Each `order_history` MongoDB document contains a **denormalized current-state view**: `order_status`, `payment_status`, `kitchen_status`, `delivery_status`, `consumer_id`, `restaurant_id`, and `total`. For example, after a successful Saga, the business statuses indicate success (`APPROVED`, `AUTHORIZED`, `APPROVED`, `CREATED`). The projection may lag at any intermediate state, including `NOT_STARTED` for Delivery. These fields are updated as Integration Events arrive, rather than assembled from source APIs at query time.

The document also contains technical metadata: `processed_message_ids` (deduplication), `source_versions` (one checkpoint per source Aggregate), `revision` (optimistic concurrency counter), and `updated_at`. Projection updates use an atomic conditional **single-document compare-and-swap**. A duplicate message does not increment the revision; a delayed older record cannot overwrite newer state, although a late creation event can fill missing order metadata. No multi-document transaction is needed for this one-order read model. The internal projection statistics count orders and distinct processed messages, not stored events.

**Storage boundaries:** PostgreSQL owns the authoritative domain events, Kafka retains the Integration Events used for streaming and replay, and MongoDB stores the current state needed by the query. The read model does not copy the event history. The in-document message-ID list is deliberately simple and grows with distinct messages; a production system would need a deduplication retention strategy or a separate Inbox, taking atomicity and MongoDB's document size limit into account.

## Kafka retention, replay and catch-up

```bash
make demo-catchup
```

This stops the History Service, creates a new Saga order, and starts History again. Kafka continues retaining the Integration Events while the consumer is offline. The group's committed offsets let it **resume without re-reading the whole topic**.

```bash
make rebuild-projection
```

This **stops the Kafka consumer**, clears **only** MongoDB's derived history documents, resets `order-history-view`'s Kafka offsets to the **earliest retained positions**, and starts the consumer again to rebuild the projection. The five PostgreSQL Event Stores are **untouched**. Run `make demo-comparison` at least once before this command so the consumer group has committed offsets.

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
| 24–30 | Event-sourced Saga participants, Saga Orchestrator including the pivot and retriable creation of Delivery, with five independent Event Stores. |
| 31–35 | Order History Query Service, API Composition vs CQRS and an independent read database. |
| 36–40 | MongoDB read model, idempotent event handlers and projection update strategies. |
| 41–44 | Kafka consumer-group offsets, eventual consistency, catch-up and reconstruction. |

**Scope and limitations:** This is a local teaching demo, not a production messaging platform. The simplified delivery transitions (no real rider allocation or tracking), unprotected MongoDB connection and reset endpoints are strictly for a trusted localhost environment; no production authentication, ACLs, DLQ, monitoring or schema migrations are provided. RabbitMQ and Kafka provide **at-least-once** delivery, not globally exactly-once processing. Source services do not share databases. The existing Saga Isolation countermeasures, circuit breakers and distributed tracing remain separate concerns.
