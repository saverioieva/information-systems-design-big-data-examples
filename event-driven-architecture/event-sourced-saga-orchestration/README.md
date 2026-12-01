# Event-Sourced Saga Orchestration

This standalone laboratory extends [Event-Sourced Orders](../event-sourced-orders/). The four business participants and the Saga Orchestrator are all event sourced. Each service owns a separate PostgreSQL instance; RabbitMQ transports durable commands and replies. The lab has **no CQRS projection, Kafka or MongoDB**. Compare it with the [Choreography lab](../event-sourced-saga-choreography/), which implements the same business workflow without a central orchestrator, and the [CQRS lab](../event-sourced-cqrs-query-service/), which adds an independent read side.

The preceding Event-Sourced Orders lab uses the Python `eventsourcing` framework. Here we deliberately implement a small explicit Event Store using `psycopg`, so the domain's `process(command)` and `apply(event)`, the Saga stream and the transactional Inbox/Outbox are visible.

## Architecture

```mermaid
flowchart LR
    Client --> Order[Order Service]
    Order --> ODB[(Order Event Store)]
    Order <-->|commands and replies| R{{RabbitMQ}}
    R <--> S[Saga Orchestrator]
    S --> SDB[(Saga Event Store)]
    R <--> A[Accounting Service]
    A --> ADB[(Accounting Event Store)]
    R <--> K[Kitchen Service]
    K --> KDB[(Kitchen Event Store)]
    R <--> D[Delivery Service]
    D --> DDB[(Delivery Event Store)]
```

Five separate PostgreSQL instances: `order-db`, `accounting-db`, `kitchen-db`, `delivery-db`, and `saga-db`. No service reads another service's database.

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

## Start and run

Requirements: Docker Engine with Compose v2 and `make`. Run from this directory. Stop the CQRS or integrated GraphQL lab first because host ports overlap.

### Updating from the previous workflow

The new workflow changes the event vocabulary, durable RabbitMQ routing and persisted Saga state. It is not a data migration for older runs. Use a fresh lab project for the revised exercises. To keep your old volumes, first run `make down` using the previous project name, then export a new `COMPOSE_PROJECT_NAME` (for example `saga-orchestration-aligned`, `saga-choreography-aligned`, or `cqrs-aligned`) in the same shell before running any Make targets. Alternatively, if the previous data is disposable, run `make reset` **once** before `make up`. `make reset` deletes the project's persisted database and broker volumes. Do not mix old pending messages or offsets with the new workflow.

```bash
make up
make demo-happy
make demo-compensation
make demo-reject-account
make demo-reject-kitchen
make demo-delivery-retry
make demo-delivery
make demo-recovery
make demo-reply-pseudo-event  # optional lecture example
make test
make down
```

`make up` starts all services and Adminer automatically. Use the same order ID to observe separate streams.

| Interface | URL |
|---|---|
| Order Swagger | <http://localhost:8211/docs> |
| Accounting Swagger | <http://localhost:8212/docs> |
| Kitchen Swagger | <http://localhost:8213/docs> |
| Saga Swagger | <http://localhost:8214/docs> |
| Delivery Swagger | <http://localhost:8216/docs> |
| Adminer | <http://localhost:8183> |
| RabbitMQ Management | <http://localhost:15683> (`lab` / `lab`) |

## Guided happy path: follow one Saga

Run `make demo-happy` or create an order manually through Order Swagger: expand `POST /orders`, click **Try it out**, paste the following JSON, click **Execute**, and copy the returned UUID. The initial result is `PENDING`.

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

Open Saga Swagger and execute `GET /sagas/{order_id}` with that UUID. Repeat the query as the workflow progresses. The Saga is `RUNNING` during `VALIDATING`, `CREATING_TICKET`, `AUTHORIZING`, `APPROVING_TICKET`, `APPROVING_ORDER`, and `CREATING_DELIVERY`. The `pivot_passed` field becomes `true` when the orchestrator processes a successful authorization reply. Only the creation of Delivery and its reply let the Saga reach `COMPLETED` (`step: DONE`).

```mermaid
sequenceDiagram
    participant O as Order
    participant S as Saga Orchestrator
    participant A as Accounting
    participant K as Kitchen
    participant D as Delivery
    O->>S: order.created
    S->>A: ValidateAccount
    A-->>S: Account validated
    S->>K: CreateTicket
    K-->>S: Ticket created
    S->>A: AuthorizeAccount (pivot)
    A-->>S: Account authorized
    S->>K: ApproveTicket
    K-->>S: Ticket approved
    S->>O: ApproveOrder
    O-->>S: Order approved
    S->>D: CreateDelivery
    D-->>S: Delivery created
    Note over S: SagaCompleted
    Note over D: Start and complete later, independently
```

All arrows represent asynchronous messages over RabbitMQ. Expected authoritative streams in default Outbox mode:

| Service | Final state | Domain events | Version |
|---|---|---|---:|
| Order | `APPROVED` | `OrderCreated`, `OrderApproved` | 2 |
| Accounting | `AUTHORIZED` | `AccountValidated`, `AccountAuthorized` | 2 |
| Kitchen | `APPROVED` | `TicketCreated`, `TicketApproved` | 2 |
| Delivery | `CREATED` | `DeliveryCreated` | 1 |
| Saga Orchestrator | `COMPLETED` | `SagaOrchestratorCreated`, six `SagaCommandRequested`, six `SagaReplyReceived`, `SagaCompleted` | 14 |

## Backward recovery and forward recovery

Run the three rejection demos (or repeat the Swagger mutation with one flag set to `true`). Each run creates a new UUID. In all failure paths the Saga reaches `COMPENSATED` and `pivot_passed: false`.

| Demo / input | Accounting | Kitchen | Order | Delivery |
|---|---|---|---|---|
| `make demo-reject-account` / `reject_account: true` | `INVALID` | Not created | `CANCELLED` | Not created |
| `make demo-reject-kitchen` / `reject_kitchen: true` | `VALIDATED` | `REJECTED` | `CANCELLED` | Not created |
| `make demo-compensation` / `reject_payment: true` | `DECLINED` | `REJECTED` | `CANCELLED` | Not created |

The last scenario exercises compensation of **two earlier local transactions**: the pending ticket and the pending order. No `AccountAuthorized` event is persisted on a declined payment.

To observe forward recovery, run `make demo-delivery-retry`. It stops only Delivery, creates an order, waits until the Saga is durably `RUNNING / CREATING_DELIVERY`, and checks that payment, ticket and order are already successful. The orchestrator does **not** compensate. The persistent `command.delivery.create` waits in Delivery's durable queue; after restart the participant processes it, records one `DeliveryCreated`, and replies. The Saga then completes. Processing exceptions before commit are nacked and requeued by the consumer; Inbox deduplication handles redelivery after commit.

For a manual experiment: stop Delivery (`docker compose stop delivery`), create a new order in Swagger, inspect Saga state and the `es.saga.delivery` queue in RabbitMQ Management, then restore it with `docker compose start delivery`. Requery the Saga and Delivery API. `make demo-recovery` instead stops Accounting at the pre-pivot validation step and restarts the orchestrator, demonstrating recovery from its own persisted event stream. It also redelivers the original order notification and verifies the stream is unchanged.

## Start and complete delivery independently

Use `make demo-delivery` or take the successful UUID from the happy path. In Delivery Swagger, run `GET /deliveries/{order_id}`, then `POST /deliveries/{order_id}/start`, then `POST /deliveries/{order_id}/complete`. Repeat either successful transition. Observe `CREATED` (v1), `STARTED` (v2), `COMPLETED` (v3) and inspect `GET /events/{order_id}`. The Saga remains `COMPLETED`, version 14, with no additional Saga events.

## Inspect the five PostgreSQL Event Stores with Adminer

Open <http://localhost:8183>. Select **PostgreSQL**, Server `order-db`, `accounting-db`, `kitchen-db`, `delivery-db` or `saga-db`, database `events`, user/password `demo` / `demo`. Use Compose service names, not `localhost`. Open the `events` table or **SQL command** and run the queries below, substituting the UUID. In `saga-db`, the stream ID is `saga:<ORDER_ID>` rather than the bare UUID.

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

`make inspect-order`, `make inspect-accounting`, `make inspect-kitchen`, `make inspect-delivery` and `make inspect-saga` run equivalent SQL from the terminal. `aggregate_heads.version` is the stream's concurrency checkpoint. `inbox.message_id` provides deduplication. `outbox.published_at` tracks confirmed publications, not exactly-once processing. In RabbitMQ Management, inspect `es.saga.bus` and the `es.saga.*` queues; do not consume messages destructively while the demo runs.

## Why this lab uses an explicit Event Store

The explicit Event Store in [`lab/storage.py`](lab/storage.py) uses `psycopg`, not the Python `eventsourcing` library. This makes the transaction boundary visible: `execute()` locks the aggregate head (`SELECT ... FOR UPDATE`), checks the Inbox for a repeated message ID, replays the stream with `evolve()`, evaluates the local command, and commits new events, the stream-head version, applicable Inbox records and Outbox intents together. Publishing to RabbitMQ happens separately; duplicate deliveries are possible. The store uses a unique `(aggregate_id, version)` constraint and does not implement the snapshot mechanism from the earlier Order lab.

The `events.aggregate_id` and `events.version` columns correspond to `originator_id` and `originator_version` in the [framework-based Event-Sourced Orders lab](../event-sourced-orders/). Likewise, `event_type` and `payload` correspond conceptually to the framework's `topic` and `state`, but use a different physical encoding. `event_id` identifies a stored event; `inbox.message_id` identifies an incoming message. See the [chapter-wide comparison](../README.md#event-sourcing-framework-based-vs-explicit-implementation).

The optional pseudo-event reply exercise below persists a reply intent as `SagaReplyRequestedEvent` instead of the default reply Outbox entry. It retains a separate publication checkpoint; the local Event Store remains authoritative.

## Follow commands, local decisions and durable replies

```mermaid
sequenceDiagram
    participant S as Saga Orchestrator
    participant R as RabbitMQ
    participant H as AccountingSagaHandler
    participant A as AggregateApplicationService
    participant P as Accounting PostgreSQL
    S->>R: command.account.authorize
    R->>H: deliver command
    H->>A: AuthorizeAccount local command
    A->>P: load validated aggregate and replay events
    A->>A: process(command) -> AccountAuthorized
    A->>P: commit event + Inbox + reply Outbox
    P-->>A: committed
    H-->>R: ACK inbound command
    P-->>R: Outbox relay publishes reply.account.authorized
    R-->>S: reply; advance Saga
```

The Saga chooses commands, but does not write another Aggregate's events. Each participant uses `process(command, state)` for invariants and `apply(role, state, event)` for replay. `AggregateApplicationService` uses the resulting state to choose a reply. Even a valid no-op command with a new message ID must create a durable reply intent. Redelivery of an identical message ID creates neither another domain event nor another reply.

| Code | Responsibility |
|---|---|
| [`lab/domain.py`](lab/domain.py) | Typed local commands, domain decisions and event replay |
| [`lab/saga_handlers.py`](lab/saga_handlers.py) | Order, Accounting, Kitchen and Delivery participant adapters; orchestrator adapter |
| [`lab/orchestration.py`](lab/orchestration.py) | Persisted workflow, next command, pivot and compensation decisions |
| [`lab/application.py`](lab/application.py) | Application service, default Outbox reply or optional pseudo-event |
| [`lab/storage.py`](lab/storage.py) | Atomic local events, Inbox and Outbox, concurrency and pseudo-event checkpoint |
| [`lab/messaging.py`](lab/messaging.py) | Durable queues, publisher confirms and retry/redelivery |
| [`scripts/demo.py`](scripts/demo.py) | Runnable business and failure scenarios |

## Optional slide 28 demo: Saga replies as Event Store pseudo-events

**Learning goal:** distinguish **a domain event** (`AccountValidated`) from **a technical reply-request event** (`SagaReplyRequestedEvent`). Both can be persisted in the Accounting participant's local Event Store, but they have different producers and meanings. The `AccountAuthorization` Aggregate's `process(ValidateAccount)` produces **only** the domain event; `AggregateApplicationService` creates the pseudo-event to reliably remember the Saga reply.

### Compare the two architectures

| | Default: Transactional Outbox | Optional: Event Store pseudo-event (Richardson) |
|---|---|---|
| Reply intent is written to | `outbox` in Accounting PostgreSQL | `events` as `SagaReplyRequestedEvent` in Accounting PostgreSQL |
| Business event | `AccountValidated`, when state changes | Same `AccountValidated` |
| Who sends the reply? | RabbitMQ Outbox relay | `SagaReplyRequestedEventHandler` (event stream subscriber implemented by `send_pending_reply_events()`) |
| Publisher progress | `outbox.published_at` | `saga_reply_publications.published_at`, keyed by pseudo-event ID |
| No-op domain command | Still records reply Outbox row | Still records reply pseudo-event |
| Idempotency | `inbox.message_id`, atomic with effects | Same `inbox.message_id`, atomic with events |
| Reliable delivery guarantee | At least once; receiver deduplicates | At least once; receiver deduplicates |

**Not an orchestrator event:** the pseudo-event is stored in **Accounting's own** `events` table, alongside that participant's domain events. It is not stored in `saga-db`. Replaying it advances the Account stream's version but does **not** change the Account's business status or send a reply. The separate publisher is responsible for sending. `event_id` uniquely identifies each stored event; `causation_message_id` points to the incoming Saga command; `reply.message_id` identifies the outbound reply and supports downstream Inbox deduplication.

```mermaid
sequenceDiagram
    participant S as Event-Sourced Saga Orchestrator
    participant B as RabbitMQ
    participant H as AccountingSagaHandler
    participant A as AggregateApplicationService
    participant P as Accounting PostgreSQL
    participant E as SagaReplyRequestedEventHandler
    S->>B: command.account.validate (message_id=m1)
    B->>H: Saga command m1
    H->>A: ValidateAccount (local command)
    A->>A: process(command) -> AccountValidated
    A->>P: One transaction: domain event + SagaReplyRequestedEvent + inbox(m1)
    P-->>A: COMMIT
    H-->>B: ACK inbound command
    Note over E,P: Demo initially pauses event publisher
    E->>P: Scan unpublished SagaReplyRequestedEvent
    P-->>E: Persisted reply envelope
    E->>B: Publish reply.account.validated with confirmation
    E->>P: Record publisher checkpoint (after confirmation)
    B-->>S: Saga reply
```

### Run the complete failure/recovery example

From **this directory**, with Docker Compose and Make installed, run:

```bash
make demo-reply-pseudo-event
```

The command runs `make up` first, then executes the following steps **without deleting existing volumes**:

1. **Pause the pseudo-event publisher:** recreate only the Accounting service with `SAGA_REPLY_MODE=pseudo-event` and `SAGA_PSEUDO_REPLY_PUBLISHER_ENABLED=0`. Its RabbitMQ command consumer stays active, so it can still process an incoming command and commit the two events.
2. **Create an Order** (a new ID is printed) and wait for Accounting's Event Store to contain **`AccountValidated` and `SagaReplyRequestedEvent`** in versions 1 and 2. The Saga Orchestrator remains in **`VALIDATING`**: without publication there is no validation reply to advance the Saga. This demonstrates why persisting the reply intent protects it against a process crash.
3. **Redeliver the identical command** with the same `message_id`: Accounting's Inbox skips it, so the event stream still contains exactly **two events**. Then send a **new message ID** requesting an already-validated Account. `process()` generates **no additional `AccountValidated`**, but the application commits a **second `SagaReplyRequestedEvent`** at version 3. Two reply intents are now waiting in the Event Store.
4. **Restart Accounting with the publisher enabled.** The event handler scans stored pseudo-events, publishes both replies with RabbitMQ confirmations, and writes their checkpoints to `saga_reply_publications`. The orchestrator accepts the reply appropriate to its current step; extra/out-of-step replies do not advance the Saga again. The subsequent authorization also uses the pseudo-event strategy and its reply is persisted separately. Ticket approval, order approval, and delivery creation then complete the Saga.
5. **Restore normal operation:** the Make target automatically recreates Accounting in default `SAGA_REPLY_MODE=outbox` on exit (including failure). Existing committed pseudo-events/checkpoints remain available to inspect. Ordinary `make demo-happy` continues using Outbox, and the separate CQRS lab always uses the default Outbox reply strategy.

Expected Accounting stream after recovery:

| Version | Event |
|---:|---|
| 1 | `AccountValidated` |
| 2 | `SagaReplyRequestedEvent` (validation reply) |
| 3 | `SagaReplyRequestedEvent` (new no-op validation request) |
| 4 | `AccountAuthorized` (pivot) |
| 5 | `SagaReplyRequestedEvent` (authorization reply) |

The first two validation replies are persisted while the publisher is paused; the third reply is generated later when the Saga reaches authorization. There are three distinct incoming command IDs. The duplicate delivery does not add a row or event.

### Explore the actual persisted data in Adminer

With the stack running, open **<http://localhost:8183>**, choose **PostgreSQL**, Server **`accounting-db`**, Database **`events`**, User/Password **`demo` / `demo`**. In the **SQL command** screen, replace `<ORDER_ID>` with the Order ID printed by the demo:

```sql
-- The authoritative Accounting stream: TWO business events and THREE reply intents.
SELECT aggregate_id, version, event_type, payload
FROM events
WHERE aggregate_id = '<ORDER_ID>'
ORDER BY version;

-- Show which incoming message caused each reply and which replies were sent.
SELECT e.version, e.event_type,
       e.payload->>'causation_message_id' AS incoming_message_id,
       e.payload->'reply'->>'message_id' AS outgoing_reply_id,
       e.payload->'reply'->>'type' AS reply_type,
       p.published_at AS reply_published_at
FROM events e
LEFT JOIN saga_reply_publications p ON p.event_id = e.event_id
WHERE e.aggregate_id = '<ORDER_ID>'
ORDER BY e.version;

-- Prove these replies did NOT use a reply Outbox row for this order.
-- Other Outbox rows may still exist for integration events.
SELECT routing_key, payload, published_at
FROM outbox
WHERE payload->>'order_id' = '<ORDER_ID>' AND routing_key LIKE 'reply.%';

-- Join the causation IDs to Inbox to inspect ONLY this order's three
-- distinct processed commands (the duplicate did not create a fourth row).
SELECT DISTINCT i.message_id, i.processed_at
FROM inbox i
JOIN events e ON (e.payload->>'causation_message_id')::uuid = i.message_id
WHERE e.aggregate_id = '<ORDER_ID>' AND e.event_type = 'SagaReplyRequestedEvent'
ORDER BY i.processed_at;
```

You should find **five events** for the example Order (versions `1` through `5`), exactly **three** pseudo-events with non-NULL publication timestamps, **zero matching `reply.%` Outbox rows**, and three processed command IDs in Accounting's Inbox for this Order. If `published_at` is still NULL, inspect `docker compose logs accounting` for the publisher's error/retry messages; the durable event remains available for recovery.

### Read the code and understand failure semantics

The toggle lives in [`lab/application.py`](lab/application.py): `SAGA_REPLY_MODE=outbox` (default) appends `decision.messages`; `SAGA_REPLY_MODE=pseudo-event` appends `SagaReplyRequestedEvent` into `decision.events`. The event contains a complete reply envelope plus `causation_message_id`. [`lab/storage.py`](lab/storage.py) inserts it **in the same PostgreSQL transaction** as the Aggregate's domain events and the Inbox marker. [`lab/messaging.py`](lab/messaging.py) runs the asynchronous event handler: it calls `send_pending_reply_events()` to read committed pseudo-events and records publication confirmations in `saga_reply_publications`.

If the handler crashes **before** publishing, the event is still present and the next process retries it. If the broker confirms but the process crashes **before recording** the checkpoint, the handler may publish the reply again: therefore the delivery semantics are **at least once, not exactly once**. The Saga Orchestrator's own Inbox prevents the duplicate message from changing its state twice. The technical event is intentionally included in the stream to illustrate the slide's technique; production systems should explicitly choose whether such transport-oriented events belong in their domain stream or whether an independent Outbox is preferable.

**Scope:** only Accounting is switched to pseudo-events in this example, to make the alternative easy to observe. Kitchen, Order and Delivery remain on the Outbox strategy; the Saga Orchestrator remains Event-Sourced independently. This is a pedagogical toggle, **not a mixed-strategy architecture recommendation**.


## Scope

This lab teaches event-sourced Saga participants, the event-sourced orchestrator, compensatable/pivot/retriable transactions, and reliable asynchronous coordination. There is no distributed transaction, real payment provider, rider allocation, production retry scheduler or globally exactly-once delivery. `make test` executes local tests in a container; the end-to-end Docker demos should also be run on the lab machine. `make down` preserves data; `make reset` removes the project's volumes.
