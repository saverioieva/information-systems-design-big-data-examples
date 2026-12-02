# Event-Sourced Saga + Kafka + MongoDB Order History Service (CQRS)

This laboratory extends [Event-Sourced Saga Orchestration](../event-sourced-saga-orchestration/) **without changing its business workflow**. Order, Accounting, Kitchen, Delivery and the Saga Orchestrator each own an independent PostgreSQL Event Store. Payment authorization is the pivot; the Saga completes only after the retriable creation of Delivery. A separate external, query-only Order History Service owns MongoDB. Kafka streams business Integration Events into its projection; RabbitMQ continues to handle Saga commands and replies.

The use case is the **same `findOrder(orderId)` query**, implemented in two ways:

1. **API Composition**: the external History Service calls the internal Order, Accounting, Kitchen and Delivery REST APIs **on every request**. Those calls are affected by network latency, timeouts, partial outages and mixed-time snapshots; we recap circuit breakers and other mitigation approaches rather than reimplementing them.
2. **CQRS**: the History Service reads **one local materialized business view** and its metadata in a snapshot-consistent MongoDB transaction, asynchronously maintained from Kafka events. It is independent of source-service availability at query time, but may lag behind the authoritative events.

The MongoDB projection stores **current query state**, not an event log. This is a simplified Order History Service inspired by the query-only service discussed in *Microservices Patterns* (Richardson): its sources are Order, Accounting, Kitchen and Delivery. The Saga Orchestrator owns its own stream and publishes terminal Saga outcome markers for consistency checks; it does not contribute business fields to the view.

**CQRS does not require Event Sourcing, Kafka, MongoDB, or physically separate databases.** Those are deliberate design choices here to connect the chapter's Event Sourcing, event streaming, NoSQL and cross-service query topics.

## Persistence implementation: Event Store vs. read model

[`app/shared/es_model.py`](app/shared/es_model.py) uses the `eventsourcing` `Aggregate`, `Application`, native PostgreSQL recorder, mapper and repository. Business decisions remain explicit in the service-owned `app/<service>/domain.py` modules; each `LabAggregate` event invokes the pure `apply()` reducer. The native repository loads the latest snapshot and replays subsequent events. Snapshots are taken at every second version so they are visible even in a short Saga. `make inspect-snapshots` displays the Order store snapshots.

[`app/shared/storage.py`](app/shared/storage.py) extends `PostgresApplicationRecorder` (pinned `eventsourcing==9.4.4`) with a transaction hook. An advisory transaction lock and expected-version check protect even eventless commands. Inbox deduplication, native event inserts and outgoing Outbox intents commit in the same PostgreSQL transaction. Snapshot persistence is derived and separate from this correctness boundary. RabbitMQ publishing and acknowledgements remain at least once; duplicate delivery is safe.

In Adminer, **`labapplication_events`** is the authoritative table (`originator_id`, `originator_version`, `topic`, `state`, `notification_id`); **`labapplication_snapshots`** contains framework snapshots. The read-only SQL views `events` and `aggregate_heads` expose the business `event_type`, `payload` and current version for existing inspection commands. They are not duplicate stores or mutable tables. `topic` identifies the Python event class (`Created` / `Changed`); `event_type` identifies the business fact. `event_id` identifies a particular event; `originator_id` identifies its aggregate. Business UUIDs are used directly; the Saga's logical key `saga:<order-id>` maps to a deterministic UUID.

```sql
SELECT originator_id, originator_version, topic, convert_from(state,'UTF8')::jsonb AS state
FROM labapplication_events ORDER BY notification_id;
SELECT originator_id, originator_version, topic FROM labapplication_snapshots;
```

Run `make test` for unit tests and `make test-postgres` after `make up` for the real recorder rollback/deduplication test in a disposable database. See the [chapter-wide implementation notes](../README.md#event-sourcing-with-reliable-messaging).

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
    Saga -.->|terminal Saga outcome Outbox| Rabbit
    Rabbit -->|durable integration queue| Bridge[RabbitMQ-to-Kafka Bridge]
    Bridge -->|key = order_id| Kafka[(Kafka: orders.integration)]
    Kafka -->|group = order-history-view| History
```

There are **six physically separate databases**: five PostgreSQL instances with authoritative event streams and a sixth database of a different type, MongoDB, owned exclusively by the History Service. MongoDB contains **derived read documents**, not an authoritative Event Store. No service reads another service's database.

### Why use RabbitMQ and Kafka together?

- **RabbitMQ** retains the preceding **Saga Orchestration** of durable **commands and replies** (not choreography).
- Every participant appends its domain events and its outgoing Integration Event into the **same local PostgreSQL transaction** (Outbox pattern). The orchestrator uses the same mechanism for its terminal Saga outcome marker.
- The existing Outbox relays publish those selected notifications to RabbitMQ. A **durable bridge queue** receives only `integration.#` messages; the bridge publishes each record to Kafka with **`key=order_id`** and acknowledges RabbitMQ **only after Kafka delivery confirmation**.
- **Kafka** retains records in the `orders.integration` topic (3 partitions). The History Service is a separate consumer group, `order-history-view`, and explicitly commits partition offsets **only after the MongoDB projection update succeeds**.
- Crash/retry can still cause **duplicate Kafka records**: the History projection uses message IDs to ignore duplicates and per-source stream versions to reject stale **state** updates, atomically across the three live MongoDB collections in one local transaction. Producer idempotence alone does not provide end-to-end exactly-once semantics.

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

The participant adapters under `app/<service>/adapters/messaging.py` convert incoming requests such as `command.account.authorize` into domain objects such as `AuthorizeAccount`. `app/domain.py` dispatches **pure `process(command, state)`** decisions and `apply(role, state, event)` replay to each service’s own `domain.py`, with no RabbitMQ knowledge. `app/shared/application.py` coordinates Event Store persistence and the Outbox reply message; `app/orchestrator/application.py` owns the Saga state machine and chooses the next command. **Kafka consumers and MongoDB projection handlers are separate read-side concerns**, not participant Saga handlers: they consume *Integration Events* to update query documents and never issue commands to authoritative Aggregates.

The business workflow and Saga message contracts are identical to the standalone Orchestration lab. Only the external Kafka/MongoDB read side is added here. Delivery creation is a retriable Saga step; starting and completing delivery are independent local transactions.

**Participant replies use the same Outbox-only strategy as the separate Orchestration lab:** the authoritative participant `events` inspection view contains `AccountValidated`, `AccountAuthorized`, `TicketCreated`, `TicketApproved` and similar domain events; reply envelopes (`reply.*`) are stored in `outbox`, not as `SagaReplyRequested` pseudo-events. The latter technique is a valid alternative discussed in the lecture slides, but not implemented here. The CQRS Kafka bridge publishes **integration events**, not Saga reply messages.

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

**Upgrading from an earlier version?** Run `make reset` once in this project before `make up`. This intentionally deletes all its PostgreSQL, MongoDB, RabbitMQ, Kafka and demo volumes; no migration is provided. If you also used the GraphQL capstone, reset that separate Compose project from its own directory. Do not reset unrelated labs.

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
make test-mongo
make down
```

The main external REST API is the **Order History Service**, Swagger **<http://localhost:8215/docs>**:

```text
GET /find-order/{order_id}/composition   # live 4-service HTTP composition
GET /find-order/{order_id}/cqrs          # local MongoDB projection
```

`make demo-comparison` creates an Order, waits for Saga completion and the Kafka-driven MongoDB projection, then calls both `findOrder` strategies **for the same order**. Responses include Order, payment, Kitchen and Delivery status. Timings are observations, **not a benchmark**.

### Updating from the previous workflow

The previous embedded MongoDB document layout is not supported. The current lab uses a single-node MongoDB replica set (`rs0`), initialized by the container health check, and separates the read view, snapshots and processing metadata. Start with empty volumes using `make reset` as above; there is no compatibility/migration path. For later ordinary code-only updates, `make up` rebuilds the service images and the demo targets rebuild their tools image (`--build`).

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

Open <http://localhost:8184>, select PostgreSQL, server `order-db`, `accounting-db`, `kitchen-db`, `delivery-db` or `saga-db`, database `events`, user/password `demo` / `demo`. Inspect the read-only `events` view using the following SQL (the Saga stream ID is `saga:<ORDER_ID>`):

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

The participant Integration Events are stored in their Outboxes, then published to RabbitMQ and forwarded by the bridge. In Kafka UI (<http://localhost:8087>), select topic `orders.integration`, open Messages, and filter by the UUID key. Observe the business facts, source versions and offsets. These are public Integration Events, including the terminal Saga outcome marker, not Saga commands, replies or the orchestrator's private Domain Events.

### Browse the CQRS read model using Mongo Express

Open <http://localhost:8187>, choose database `order_history` and collection `order_history`. Find the document with `_id` equal to your order UUID. Wait for catch-up and refresh; the current-state document should show:

```json
{
  "order_status": "APPROVED",
  "payment_status": "AUTHORIZED",
  "kitchen_status": "APPROVED",
  "delivery_status": "CREATED"
}
```

The document also contains `_id`, `consumer_id`, `restaurant_id` and `total`, and **nothing else**. Open `projection_metadata` with the same `_id` for `source_versions` (expected `order: 2`, `accounting: 2`, `kitchen: 2`, `delivery: 1`), `processed_message_ids`, `revision`, `updated_at` and any pending observations. Open `aggregate_snapshots` with the same `_id` to inspect the local framework snapshots under `sources`. There is no timeline. In History Swagger (<http://localhost:8215/docs>), execute both `GET /find-order/{order_id}/composition` and `GET /find-order/{order_id}/cqrs` with the same UUID. The live strategy calls the four business services; the CQRS strategy reads the local view and metadata within one MongoDB snapshot transaction. Compare their business fields and `queried_services`, not just latency.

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
6. In Mongo Express refresh the same document. `delivery_status` becomes `COMPLETED` in `order_history`; in `projection_metadata`, `source_versions.delivery` becomes 3. Other business fields are unchanged; there is no event timeline in MongoDB.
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
    H->>Mongo: Snapshot transaction: view + metadata by orderId
    Mongo-->>H: Precomputed order view + metadata
    H-->>Client: One local query result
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
    H->>Mongo: Transaction: update view, metadata and snapshot if due
    Mongo-->>H: Commit OK
    H->>Kafka: Commit Kafka offset
```

Each `order_history` MongoDB document contains a **denormalized current-state view**: `order_status`, `payment_status`, `kitchen_status`, `delivery_status`, `consumer_id`, `restaurant_id`, and `total`. For example, after a successful Saga, the business statuses indicate success (`APPROVED`, `AUTHORIZED`, `APPROVED`, `CREATED`). The projection may lag at any intermediate state, including `NOT_STARTED` for Delivery. These fields are updated as Integration Events arrive, rather than assembled from source APIs at query time.

Technical state lives separately in `projection_metadata` and `aggregate_snapshots`. The consumer uses one MongoDB replica-set transaction to update the view, exact-event deduplication marker, source versions, observation tail and any due snapshot. A duplicate message does not increment the revision; a delayed older record cannot overwrite newer state, although a late creation event can fill missing order metadata. MongoDB retries transient transaction write conflicts. Kafka commits its offset only after the transaction succeeds. The query reads the view and metadata using one snapshot transaction, so the exact-event check cannot observe a newer metadata state than the view. The internal projection statistics count orders and distinct processed messages, not stored events. No distributed transaction or additional database is introduced; all four collections belong to History's own MongoDB database.

**Storage boundaries:** PostgreSQL owns the authoritative domain events, Kafka retains the Integration Events used for streaming and replay, and MongoDB stores the current state needed by the query. The read model does not copy the event history. The message-ID list in `projection_metadata` is deliberately simple and grows with distinct messages; a production system would need a deduplication retention strategy or a separate Inbox, taking atomicity and MongoDB's document size limit into account.

## Kafka retention, replay and catch-up

```bash
make demo-catchup
```

This stops the History Service, creates a new Saga order, and starts History again. Kafka continues retaining the Integration Events while the consumer is offline. The group's committed offsets let it **resume without re-reading the whole topic**.

```bash
make rebuild-projection
```

This **stops the Kafka consumer**, clears **only** MongoDB's three live derived collections (retaining any saved checkpoint), resets `order-history-view`'s Kafka offsets to the **earliest retained positions**, and starts the consumer again to rebuild the projection. The five PostgreSQL Event Stores are **untouched**. Run `make demo-comparison` at least once before this command so the consumer group has committed offsets.

**Critical limitation:** Kafka retention is finite unless configured otherwise. Replaying from the earliest *retained* Kafka offset can reconstruct a complete view only while the required Integration Event history is still available. A production rebuild needs a retained authoritative event archive, a durable source replay mechanism, or a coordinated snapshot/backfill strategy. This differs from the local authoritative Event Store replay demonstrated in the Event-Sourced Orders lab.

## Optional consistency tokens: a command versus a completed Saga

The command returns `event_id`, the UUID of its committed Domain Event. The same UUID becomes `message_id` in the Integration Event. A no-op retry returns the latest existing event ID, not an invented event. The query checks the marker and the view within a **single snapshot-consistent MongoDB transaction**.

```bash
make demo-consistency-token
```

The automated demo pauses and resumes only `stream-bridge`, not the Query API. To repeat the experiment manually, run `docker compose stop stream-bridge`. Create a fresh order in Order Swagger (`http://localhost:8211/docs`, `POST /orders`); copy its `order_id` and `event_id`. In History Swagger (`http://localhost:8215/docs`), select `GET /find-order/{order_id}/cqrs`, fill in both fields and execute. The automated demo shows HTTP 409 while the bridge is stopped. Run `docker compose start stream-bridge` and repeat the **same query with the same token**; once consumed, the result is HTTP 200.

```json
{"detail": {"code": "PROJECTION_NOT_READY", "event_id": "<EVENT_ID>", "retryable": true}}
```

Without a token the original eventually consistent semantics remain (404 if no view, possibly stale 200 otherwise). An exact-event token proves only that the specified event for that order has been incorporated; it does not wait for Saga completion, unrelated events or a globally consistent snapshot. Unknown/mismatched IDs also return 409; clients should bound their retries. In Kafka UI compare the token with the Integration Event `message_id`. In Mongo Express inspect `projection_metadata.processed_message_ids`.

### Saga consistency token (all effects of the terminal workflow)

Saga completion and projection catch-up are independent asynchronous milestones. `POST /orders` returns both optional query tokens immediately, for example (IDs abbreviated for readability):

```json
{"order_id": "ORDER_ID", "status": "PENDING", "event_id": "E1", "saga_token": "E1"}
```

This lab uses the actual `OrderCreated` Event ID as the Saga's correlation ID (`saga_id` in command/reply envelopes) and as its public consistency token. This is a convention, not a universal Saga requirement: one order creation starts exactly one Create Order Saga. No additional public UUID is generated. The orchestrator's internal event-stream lookup remains `saga:<order_id>`; it is not the correlation ID. Subsequent order and delivery events have their own distinct Event IDs. The order's original `saga_token` remains stable after updates.

| Query arguments (both optional) | Guarantee |
|---|---|
| Neither | Ordinary eventually consistent read; no freshness requirement. |
| `event_id` | The single requested Integration Event has been incorporated. |
| `saga_token` | A terminal outcome and every required Integration Event of that Saga have been incorporated. |
| Both | Both guarantees must hold. |

Although `event_id` and `saga_token` have the same value in the creation response, they express different requirements. No orchestrator polling is required to obtain or use the Saga token. Immediately use either scalar in History Swagger (<http://localhost:8215/docs>) or HTTP:

```bash
# Ordinary read
curl 'http://localhost:8215/find-order/ORDER_ID/cqrs'
# Read after OrderCreated
curl 'http://localhost:8215/find-order/ORDER_ID/cqrs?event_id=E1'
# Read after the entire Saga (same creation ID, different parameter)
curl 'http://localhost:8215/find-order/ORDER_ID/cqrs?saga_token=E1'
# Require both Saga completion and a later Delivery transition
curl 'http://localhost:8215/find-order/ORDER_ID/cqrs?saga_token=E1&event_id=LATER_EVENT_ID'
```

The orchestrator records the actual Integration Event IDs reported by the Order creation notification and every accepted participant reply. It persists them in `SagaOrchestratorCreated` and `SagaReplyReceived`. On `SagaCompleted` or `SagaCompensated`, it writes a terminal Integration Event (`integration.saga.completed` or `integration.saga.compensated`) to its Transactional Outbox in the same PostgreSQL transaction as the terminal domain event. The RabbitMQ-to-Kafka bridge delivers that marker to the Query Event Handler using the existing `integration.#` binding. For a successful Saga, the marker looks like this (IDs abbreviated):

```json
{
  "message_id": "TERMINAL_MESSAGE_ID",
  "type": "integration.saga.completed",
  "source": "saga",
  "order_id": "ORDER_ID",
  "saga_id": "E1",
  "data": {
    "saga_token": "E1",
    "status": "COMPLETED",
    "required_event_ids": ["E1", "E2", "E3", "E4", "E5", "E6", "E7"]
  }
}
```

The seven IDs correspond to OrderCreated, AccountValidated, TicketCreated, AccountAuthorized, TicketApproved, OrderApproved and DeliveryCreated. A compensated Saga includes only the events that actually occurred, including rejection and compensation. The terminal message's own ID is separate from the creation ID. The required IDs are server-side metadata, not client-supplied input; receipt of the terminal marker alone does not establish projection readiness.

The Query Event Handler stores the marker in `projection_metadata.saga_outcome`, atomically with processing metadata. It tests the requested token against this marker and checks that every required ID appears in `processed_message_ids`, even if the marker arrived before participant events. It reads the view and metadata within one MongoDB snapshot transaction, without synchronous requests to the orchestrator or other services. Full replay and checkpoint rebuild both preserve this guarantee. `order_history` remains business-only, and the marker is not a fifth source aggregate or a source snapshot.

When the terminal marker has not yet been observed, the Saga-token query returns HTTP 409, `PROJECTION_NOT_READY`, `retryable: true`, and `saga_outcome_pending: true`. When the marker is present but some required events are missing, `saga_outcome_pending` is false and `missing_event_ids` identifies the missing events. A token for another order cannot satisfy the check. Retry the identical query with bounded retries; there is no need to change the token. An optional `GET /sagas/{order_id}` (Orchestrator Swagger: <http://localhost:8214/docs>) still exposes authoritative workflow status, the stable token, and the accumulated IDs for inspection, not as a prerequisite to the CQRS query.

Both tokens are lower bounds on consistency, not authorization credentials or historical snapshots. The Saga token covers Delivery creation but not the independent DeliveryStarted/DeliveryCompleted events; use their own Event IDs for those later commands. An empty Saga token is invalid.

```bash
make demo-saga-consistency-token
```

The demo pauses Delivery, creates an order and uses the two IDs returned by that very response: the exact-event query succeeds while the Saga-token query returns 409. It stops the bridge, restarts Delivery and verifies authoritative Saga completion for demonstration purposes only. The Saga-token query still returns 409 while the bridge is stopped. After the bridge resumes, the same Saga token succeeds once the terminal marker and all required business events have been incorporated. `make demo-consistency-token` separately demonstrates the single-event case.

**Upgrade:** the previous array-shaped Saga token contract is replaced by a scalar ID, and old terminal workflows have no new outcome marker. Run `make reset` then `make up` before using this revision (reset deletes all local project volumes; no migration is provided). The GraphQL capstone uses this exact backend and requires its own reset when upgrading.


## Query-side aggregate snapshots and incremental rebuild

The Kafka handler in `app/query/kafka_worker.py` passes **incremental** Integration Events to `QueryStore.project()`. Producers do not send snapshots. [`app/query/projection_snapshot.py`](app/query/projection_snapshot.py) defines a local `SourceProjection` aggregate per source and order. The handler restores its latest framework `Snapshot`, replays the short pending observation tail, applies the new event and materializes the fields. It takes a snapshot on the first observation and at every second observation thereafter (observations 1, 2, 4, 6, etc.; the local creation event is not counted). Between snapshots, `projection_metadata.pending_observations` holds at most one observation per source. Source versions and the local framework version are distinct. All updates commit in one MongoDB transaction. There is no unbounded event timeline or replicated authoritative Event Store.

This lab's out-of-order rule is safe for its specific status-replacement events and immutable order-creation metadata; arbitrary incremental deltas require gap detection and recovery. The query-side snapshot contains only query-relevant source state, not the producer's private aggregate. It is not the PostgreSQL snapshot used to accelerate command-side replay.

```bash
make demo-snapshot-rebuild
```

The demo creates an approved order, captures an offline checkpoint, starts and completes its delivery, then rebuilds the view from that checkpoint and the subsequent Kafka records. Inspect Mongo Express (`http://localhost:8187`), database `order_history`:

| Collection | Responsibility |
|---|---|
| `order_history` | Clean denormalized business view, keyed by order UUID. |
| `aggregate_snapshots` | Latest periodic `eventsourcing` snapshot per source, grouped by order UUID under `sources`. |
| `projection_metadata` | Source versions, processed message IDs, terminal Saga outcome, bounded pending observations, revision and update time, keyed by order UUID. |
| `projection_checkpoints` | Active manifest (`_id: "active"`) with Kafka offsets and one saved snapshot document per order in the active generation. |

Use `make inspect-query`, `make inspect-query-metadata` and `make inspect-query-snapshots` to inspect these responsibilities separately. `make test-mongo` runs the real replica-set integration tests against disposable databases, including rollback, periodic snapshot/tail replay, deduplication, exact-event consistency, and terminal Saga consistency with out-of-order marker delivery. Ordinary `make test` skips those integration tests unless `TEST_MONGODB_URI` is supplied.

`make snapshot-projection` stops History briefly, forces fresh checkpoint snapshots (including pending observations) and saves the committed next offsets, then resumes History. `make rebuild-from-snapshots` stops History, validates the checkpoint and Kafka retention, reconstructs the derived view, resets offsets to the checkpoint positions and restarts History to consume the tail. It compares the last demo order against live services. A record applied before shutdown but not committed can be replayed safely because the snapshot also preserves exact message IDs. If restore fails, History is intentionally left stopped; rerun the restore or perform a full replay only if all required Kafka records remain. Never manually reset offsets while the consumer is running. This is a coordinated offline teaching checkpoint, not a distributed atomic backup or an online projection migration; large deployments need streaming/batched checkpoints and retention planning.

## What to inspect in the code

| Concern | File |
|---|---|
| Typed domain commands, pure `process()` and `apply()` | `app/<service>/domain.py`, [`app/domain.py`](app/domain.py) (dispatch) |
| Dedicated participant Saga handlers and message-to-command mapping | `app/<service>/adapters/messaging.py`, [`app/saga_handlers.py`](app/saga_handlers.py) (registry) |
| Local Aggregate command application and Saga reply Outbox | [`app/shared/application.py`](app/shared/application.py) |
| Event-sourced Saga Orchestrator state machine | [`app/orchestrator/application.py`](app/orchestrator/application.py) |
| HTTP and RabbitMQ inbound routing | `app/<service>/adapters/http.py`, [`app/handlers.py`](app/handlers.py) (message dispatch) |
| PostgreSQL Event Store and transactional Outbox/Inbox | [`app/shared/storage.py`](app/shared/storage.py) |
| RabbitMQ Saga command / reply transport | [`app/shared/messaging.py`](app/shared/messaging.py) |
| RabbitMQ → Kafka bridge with delivery confirmation | [`app/stream_bridge/main.py`](app/stream_bridge/main.py) |
| Consumer group, manual Kafka commits | [`app/query/kafka_worker.py`](app/query/kafka_worker.py) |
| MongoDB materialized order view and deduplication | [`app/query/read_model.py`](app/query/read_model.py) |
| Framework aggregate snapshots on the query side | [`app/query/projection_snapshot.py`](app/query/projection_snapshot.py) |
| Checkpoint and Kafka tail replay | [`scripts/projection_checkpoint.py`](scripts/projection_checkpoint.py) |
| Integration Event → projected fields | [`app/query/projection_rules.py`](app/query/projection_rules.py) |
| API Composition and CQRS query endpoints | [`app/query/query_api.py`](app/query/query_api.py) |
| Demo comparison, outage and catch-up | [`scripts/compare.py`](scripts/compare.py) |

### Connection to the course slides

| Slide group | What this lab shows |
|---|---|
| 24–30 | Event-sourced Saga participants, Saga Orchestrator including the pivot and retriable creation of Delivery, with five independent Event Stores. |
| 31–35 | Order History Query Service, API Composition vs CQRS and an independent read database. |
| 36–40 | MongoDB read model, idempotent event handlers and projection update strategies. |
| 41–44 | Kafka consumer-group offsets, eventual consistency, catch-up and reconstruction. |

**Scope and limitations:** This is a local teaching demo, not a production messaging platform. The simplified delivery transitions (no real rider allocation or tracking), unprotected MongoDB connection and reset endpoints are strictly for a trusted localhost environment; no production authentication, ACLs, DLQ, monitoring or schema migrations are provided. RabbitMQ and Kafka provide **at-least-once** delivery, not globally exactly-once processing. Source services do not share databases. The existing Saga Isolation countermeasures, circuit breakers and distributed tracing remain separate concerns.

## Application package layout

`app/` contains all application code. Each participant owns its `domain.py` and `adapters/http.py` and `adapters/messaging.py`; Order also owns its create-order use case in `app/order/application.py`. `app/domain.py` and the handler registry are composition modules: they dispatch to the owning service without implementing its business rules. `app/shared/` contains common application execution, message contracts, the framework Event Store and broker/lifecycle adapters. `app/main.py` selects the HTTP adapter using `SERVICE_ROLE`. Each container registers only its own domain-specific routes, plus the common inspection endpoints. The shared image remains a teaching convenience; every participant still runs independently with its own PostgreSQL database.
The Saga state machine belongs to `app/orchestrator/application.py`.
The independent query-side projection, Kafka consumer, snapshot logic and query HTTP adapter live under `app/query/`; the RabbitMQ-to-Kafka bridge lives under `app/stream_bridge/`.

The previous framework topic names are registered as compatibility aliases for persisted events and snapshots. The class names, PostgreSQL table names, Compose service names and environment variables are unchanged; the Saga-token API now uses a scalar and the orchestrator emits a terminal Integration Event. Rebuild images after updating the source. The MongoDB collection layout changed in this revision: run `make reset` once before starting it with old volumes. No migration is implemented.
