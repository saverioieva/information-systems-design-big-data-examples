# Event-Sourced Saga Choreography — Order, Accounting, Kitchen and Delivery

This independent example uses **the same business workflow and pivot** as [Event-Sourced Saga Orchestration](../event-sourced-saga-orchestration/), but no central coordinator. Each participant reacts to an Integration Event, translates it into a local typed command, appends its own domain events and publishes new Integration Events via its Transactional Outbox. This lab has no Kafka or CQRS query service.

## Architecture and message ownership

```mermaid
flowchart LR
    Client --> O[Order Service]
    O --> OP[(Order Event Store)]
    O <--> R{{RabbitMQ Integration Events}}
    R <--> A[Accounting Service]
    A --> AP[(Accounting Event Store)]
    R <--> K[Kitchen Service]
    K --> KP[(Kitchen Event Store)]
    R <--> D[Delivery Service]
    D --> DP[(Delivery Event Store)]
```

Four independent PostgreSQL instances with native event/snapshot tables, `inbox` and `outbox`, plus read-only `events` and `aggregate_heads` views. RabbitMQ exchange `es.choreography.events` carries integration notifications; durable queues are `es.choreography.order`, `.accounting`, `.kitchen`, `.delivery`. No Saga Orchestrator, global Saga event stream, Saga commands/replies or shared database exists. The business workflow is distributed across the subscriptions owned by `app/<service>/adapters/messaging.py` (assembled in `app/choreography_handlers.py`).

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

## Which event triggers which local command?

| Received Integration Event | Subscriber | Local command |
|---|---|---|
| `integration.order.created` | Accounting | `ValidateAccount` |
| `integration.accounting.validated` | Kitchen | `CreateTicket` |
| `integration.accounting.invalid` | Order | `CancelOrder` |
| `integration.kitchen.created` | Accounting | `AuthorizeAccount` |
| `integration.kitchen.creation_failed` | Order | `CancelOrder` |
| `integration.accounting.declined` | Kitchen | `RejectTicket` |
| `integration.kitchen.rejected` | Order | `CancelOrder` |
| `integration.accounting.authorized` | Kitchen | `ApproveTicket` |
| `integration.kitchen.approved` | Order | `ApproveOrder` |
| `integration.order.approved` | Delivery | `CreateDelivery` |

The handler subscribes to an external business fact, but the receiving Aggregate makes its own decision. `OrderApproved` triggers Delivery creation because there is no orchestrator to send a `CreateDelivery` message. The workflow is considered fulfilled when a delivery exists, not merely when the order is approved. There is no centrally persisted `COMPLETED` Saga status. The event mapping also publishes terminal facts (`OrderCancelled`, delivery lifecycle events); they have no required subscribers in this standalone lab. Workflow routing keys use mandatory delivery and durable queues, so a missing required subscriber does not silently lose a message.

## Get started

Requirements: Docker Engine with Compose v2 and `make`. Run the following in this directory. `make up` starts all four participants, all databases, RabbitMQ and Adminer; all GUI tools are included by default.

### Updating from the previous workflow

The new framework-backed storage schema is incompatible with the earlier explicit SQL Event Store. The workflow also has its revised event vocabulary and routing. It is not a data migration for older runs. Use a fresh lab project for the revised exercises. To keep your old volumes, first run `make down` using the previous project name, then export a new `COMPOSE_PROJECT_NAME` (for example `saga-orchestration-framework`, `saga-choreography-framework`, or `cqrs-framework`) in the same shell before running any Make targets. Alternatively, if the previous data is disposable, run `make reset` **once** before `make up`. `make reset` deletes the project's persisted database and broker volumes. Do not mix old pending messages or offsets with the new workflow.

```bash
make up
make demo-happy
make demo-compensation
make demo-reject-account
make demo-reject-kitchen
make demo-duplicate
make demo-recovery
make demo-delivery-retry
make demo-delivery
make test
make down
```

| Interface | URL |
|---|---|
| Order Swagger | <http://localhost:8231/docs> |
| Accounting Swagger | <http://localhost:8232/docs> |
| Kitchen Swagger | <http://localhost:8233/docs> |
| Delivery Swagger | <http://localhost:8234/docs> |
| Adminer | <http://localhost:8185> |
| RabbitMQ Management | <http://localhost:15685> (`lab` / `lab`) |

## Guided happy path

Run `make demo-happy`, or create an order in Order Swagger using `POST /orders` → **Try it out** → the payload below → **Execute**. Copy the new UUID from the initial `PENDING` response.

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

Use `GET /orders/{order_id}` in Order Swagger, `GET /internal/authorizations/{order_id}` in Accounting, `GET /internal/tickets/{order_id}` in Kitchen, and `GET /deliveries/{order_id}` in Delivery. Refresh as needed (a 404 is possible before an Aggregate is created). Each service also has `GET /events/{order_id}`. Expected result after catch-up:

| Service | Final state | Domain events | Version |
|---|---|---|---:|
| Order | `APPROVED` | `OrderCreated`, `OrderApproved` | 2 |
| Accounting | `AUTHORIZED` | `AccountValidated`, `AccountAuthorized` | 2 |
| Kitchen | `APPROVED` | `TicketCreated`, `TicketApproved` | 2 |
| Delivery | `CREATED` | `DeliveryCreated` | 1 |

```mermaid
sequenceDiagram
    participant O as Order
    participant A as Accounting
    participant K as Kitchen
    participant D as Delivery
    O->>A: OrderCreated (integration event)
    A->>K: AccountValidated
    K->>A: TicketCreated
    A->>K: AccountAuthorized (pivot)
    K->>O: TicketApproved
    O->>D: OrderApproved
    Note over D: DeliveryCreated
```

Arrows indicate delivery of Integration Events through RabbitMQ, not direct HTTP calls or shared database writes. Compare the resulting domain streams with the Orchestration lab: they match, but there are no `SagaCommandRequested` or `SagaReplyReceived` events here.

## Compensating business failures

Run each demo or set the corresponding flag in the Swagger payload. Every run creates a new order.

| Demo / input | Accounting | Kitchen | Order | Delivery |
|---|---|---|---|---|
| `make demo-reject-account` / `reject_account: true` | `INVALID` | Not created | `CANCELLED` | Not created |
| `make demo-reject-kitchen` / `reject_kitchen: true` | `VALIDATED` | `REJECTED` | `CANCELLED` | Not created |
| `make demo-compensation` / `reject_payment: true` | `DECLINED` | `REJECTED` | `CANCELLED` | Not created |

The last scenario exercises compensation of **two earlier local transactions**: the pending ticket and the pending order. No `AccountAuthorized` event is persisted on a declined payment.

When authorization is declined, `integration.accounting.declined` triggers the compensating `RejectTicket` command locally in Kitchen. The resulting `integration.kitchen.rejected` triggers `CancelOrder` locally in Order. No participant voids an already successful payment, and no Delivery is created.

## Duplicate and recovery experiments

- `make demo-duplicate`: after a successful workflow, republish the exact same `integration.order.created` envelope with the same `message_id`; verify Accounting's stream is unchanged. The Inbox row is written atomically with the local events.
- `make demo-recovery`: stop Kitchen before validation is delivered, create an order, restart Kitchen and observe the workflow finish. RabbitMQ retains the messages while the subscriber is offline.
- `make demo-delivery-retry`: stop Delivery, create an order, observe successful authorization and ticket/order approval while Delivery is unavailable, then restart Delivery. Its durable queue retains `integration.order.approved`; exactly one Delivery aggregate is created after recovery. No pre-pivot compensation is triggered. There is no orchestrator status to inspect.

The third experiment demonstrates forward recovery after the pivot. To repeat manually, use `docker compose stop delivery`, create an order via Swagger, inspect `es.choreography.delivery` in RabbitMQ Management and the authoritative states, then `docker compose start delivery`. Exceptions before commit are requeued; duplicate deliveries after commit are ignored by Inbox. Production deployments require additional retry/dead-letter policies for permanent failures.

## Advance delivery independently

Run `make demo-delivery` or use the UUID of an existing successful order in Delivery Swagger. Call `POST /deliveries/{order_id}/start`, then `POST /deliveries/{order_id}/complete`, optionally repeating each. `GET /events/{order_id}` shows exactly `DeliveryCreated`, `DeliveryStarted`, `DeliveryCompleted`; the other services' event streams are unchanged. The final state is `COMPLETED`, version 3.

## Explore PostgreSQL with Adminer

Open <http://localhost:8185>. Select PostgreSQL, server `order-db`, `accounting-db`, `kitchen-db` or `delivery-db`, database `events`, user/password `demo` / `demo`. Do not enter `localhost`: Adminer reaches the databases by Compose service name. Select **SQL command** and query the same UUID in each service:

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

`make inspect-order`, `make inspect-accounting`, `make inspect-kitchen` and `make inspect-delivery` are terminal equivalents. In each database `labapplication_events` is authoritative; `events` and `aggregate_heads` are inspection views, `inbox` deduplicates messages and `outbox` durably records outgoing integration notifications. RabbitMQ Management displays exchange bindings and queue depth; do not destructively consume the queues during a live demo.

## Framework-backed Event Store and atomic messaging

[`app/shared/es_model.py`](app/shared/es_model.py) uses the `eventsourcing` `Aggregate`, `Application`, native PostgreSQL recorder, mapper and repository. Business decisions remain explicit in the service-owned `app/<service>/domain.py` modules; each `LabAggregate` event invokes the pure `apply()` reducer. The native repository loads the latest snapshot and replays subsequent events. Snapshots are taken at every second version so they are visible even in a short Saga. `make inspect-snapshots` displays the Order store snapshots.

[`app/shared/storage.py`](app/shared/storage.py) extends `PostgresApplicationRecorder` (pinned `eventsourcing==9.4.4`) with a transaction hook. An advisory transaction lock and expected-version check protect even eventless commands. Inbox deduplication, native event inserts and outgoing Outbox intents commit in the same PostgreSQL transaction. Snapshot persistence is derived and separate from this correctness boundary. RabbitMQ publishing and acknowledgements remain at least once; duplicate delivery is safe.

In Adminer, **`labapplication_events`** is the authoritative table (`originator_id`, `originator_version`, `topic`, `state`, `notification_id`); **`labapplication_snapshots`** contains framework snapshots. The read-only SQL views `events` and `aggregate_heads` expose the business `event_type`, `payload` and current version for existing inspection commands. They are not duplicate stores or mutable tables. `topic` identifies the Python event class (`Created` / `Changed`); `event_type` identifies the business fact. `event_id` identifies a particular event; `originator_id` identifies its aggregate. Business UUIDs are used directly; the Saga's logical key `saga:<order-id>` maps to a deterministic UUID.

```sql
SELECT originator_id, originator_version, topic, convert_from(state,'UTF8')::jsonb AS state
FROM labapplication_events ORDER BY notification_id;
SELECT originator_id, originator_version, topic FROM labapplication_snapshots;
```

Run `make test` for unit tests and `make test-postgres` after `make up` for the real recorder rollback/deduplication test in a disposable database. See the [chapter-wide implementation notes](../README.md#event-sourcing-with-reliable-messaging).

## Follow the source code

| File | Responsibility |
|---|---|
| `app/<service>/domain.py`, [`app/domain.py`](app/domain.py) | Local typed commands and pure decisions/replay; composition dispatch |
| `app/<service>/adapters/messaging.py`, [`app/choreography_handlers.py`](app/choreography_handlers.py) | Local event subscriptions, command mapping and handler registry |
| [`app/shared/application.py`](app/shared/application.py) | Executes local Aggregate decisions through the Event Store |
| [`app/shared/storage.py`](app/shared/storage.py) | Stream lock, Inbox, domain events and Integration Outbox in one transaction |
| [`app/shared/messaging.py`](app/shared/messaging.py) | RabbitMQ durable queues, confirmations, redelivery |
| `app/<service>/adapters/http.py`, [`app/shared/http.py`](app/shared/http.py) | Local HTTP adapters; common lifecycle and inspection endpoints |
| [`scripts/demo.py`](scripts/demo.py) | Happy path, rejection, duplicate, recovery and delivery scenarios |

## Scope

This is a teaching model of Event Sourcing and decentralized Saga coordination, not a payment or delivery platform. The per-order validation and authorization decisions are simulated. No Kafka or MongoDB is needed. `make test` exercises the real decision and handler code with test stores; run the Docker scenarios to validate integration. `make down` preserves data, while `make reset` deletes the project's volumes.

## Application package layout

`app/` contains all application code. Each participant owns its `domain.py` and `adapters/http.py` and `adapters/messaging.py`; Order also owns its create-order use case in `app/order/application.py`. `app/domain.py` and the handler registry are composition modules: they dispatch to the owning service without implementing its business rules. `app/shared/` contains common application execution, message contracts, the framework Event Store and broker/lifecycle adapters. `app/main.py` selects the HTTP adapter using `SERVICE_ROLE`. Each container registers only its own domain-specific routes, plus the common inspection endpoints. The shared image remains a teaching convenience; every participant still runs independently with its own PostgreSQL database.

The previous framework topic names are registered as compatibility aliases for persisted events and snapshots. The class names, PostgreSQL table names, Compose service names, environment variables and message contracts are unchanged. Rebuild images after updating the source. Back up existing data before testing the upgrade; no SQL migration or reset is intended for volumes already using the framework-backed store.
