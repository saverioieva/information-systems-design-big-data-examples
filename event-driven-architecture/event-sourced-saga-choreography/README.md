# Event-Sourced Saga Choreography — Order, Accounting and Kitchen

**Chapter 5, slide 25: “Implementing Sagas with Event Sourcing: Choreography.”** This is a **standalone runnable lab**. Three independently deployed services coordinate an Order workflow by **reacting to business integration events**. There is **no central Saga Orchestrator**, no Saga command channel, no shared database and no global Saga event stream.

The example deliberately uses a **small, explicit Python Event Store implemented with `psycopg` and PostgreSQL**, *not* the third-party Python `eventsourcing` package. Lab [`event-sourced-orders`](../event-sourced-orders/) uses the `eventsourcing` library (`Aggregate`, `@event`, repository and snapshots) to teach event-sourced persistence. This lab uses `process(command)` and `apply(event)` directly so you can trace the individual Event-Sourced Aggregate decisions, along with Inbox and Outbox. See [`event-sourced-saga-orchestration`](../event-sourced-saga-orchestration/) for the **same business scenario controlled by an Event-Sourced Saga Orchestrator**.

## What you will learn

- An **integration event** reports an accepted business fact. It is **not** a command to append that event to another service's Event Store.
- An **event handler reacts to an integration event** by issuing a **local, typed domain command**. The local Aggregate validates the command and generates *its own* domain events.
- Each service stores its domain events, the inbound **Inbox message ID** (where applicable), and outbound **Outbox integration events** in **one PostgreSQL transaction**. The broker publisher runs *after commit*.
- The happy path, compensation path and duplicate-delivery behavior are visible without a central workflow controller.

## Architecture and message ownership

```mermaid
flowchart TD
    Client[Client POST /orders] --> O[Order Service]
    O --- OP[(Order PostgreSQL Event Store)]
    O -->|OrderCreated via local Outbox| R{{RabbitMQ topic exchange}}
    R -->|integration.order.created| A[Accounting Event Handler]
    A --> AC[AuthorizeAccount local command]
    AC --> AA[Account Aggregate]
    AA --- AP[(Accounting PostgreSQL Event Store)]
    AA -->|AccountAuthorized via local Outbox| R
    R -->|integration.accounting.authorized| K[Kitchen Event Handler]
    K --> KC[PrepareTicket local command]
    KC --> KA[Kitchen Aggregate]
    KA --- KP[(Kitchen PostgreSQL Event Store)]
    KA -->|TicketAccepted or TicketRejected| R
    R -->|integration.kitchen.accepted| OA[Order Handler: ApproveOrder]
    OA --> O
    R -->|integration.kitchen.rejected| AV[Accounting Handler: VoidAuthorization]
    AV --> AA
    AA -->|AuthorizationVoided| R
    R -->|integration.accounting.voided| OC[Order Handler: CancelOrder]
    OC --> O
```

**Three independent PostgreSQL databases**: `order-db`, `accounting-db` and `kitchen-db`, each named database `events` with separate Docker volumes. Each service has its own `events`, `aggregate_heads`, `inbox`, `outbox` tables. RabbitMQ (`es.choreography.events` topic exchange) transports **integration notifications** only; it does not store authoritative Aggregate history. Each destination has a durable queue (`es.choreography.order`, `.accounting`, `.kitchen`). No service reads another service's database.

### Which event triggers which local command?

| Published integration event | Subscriber and handler | Local command | New authoritative domain event |
|---|---|---|---|
| `integration.order.created` | `AccountingEventHandler` | `AuthorizeAccount` | `AccountAuthorized` |
| `integration.accounting.authorized` | `KitchenEventHandler` | `PrepareTicket` | `TicketAccepted` **or** `TicketRejected` |
| `integration.kitchen.accepted` | `OrderEventHandler` | `ApproveOrder` | `OrderApproved` |
| `integration.kitchen.rejected` | `AccountingEventHandler` | `VoidAuthorization` | `AuthorizationVoided` (compensation) |
| `integration.accounting.voided` | `OrderEventHandler` | `CancelOrder` | `OrderCancelled` (finishes compensation) |

**Terminal domain events** `OrderApproved` and `OrderCancelled` remain in the Order Event Store but are **not published to RabbitMQ in this minimal lab**: no participant needs to react to them, and publishing unroutable messages would leave Outbox rows retrying. This selective integration-event mapping prevents feedback loops and keeps all published routing keys associated with a destination queue. In this simplified lab, the `reject_kitchen` input flag is passed through the Order/Accounting event payload to let Kitchen deterministically accept or reject a ticket; it represents a controllable demo decision rather than a production payment/restaurant integration.

## Get started

Requirements: Docker Compose v2 and `make`. **Run all commands from this directory**. The stack is independent of Kafka, Debezium, the orchestrated Saga and CQRS; it does not require those other labs to be running.

```bash
make up
make demo-happy
make inspect-order
make inspect-accounting
make inspect-kitchen
make demo-compensation
make demo-duplicate
make test
make down
```

| Command | What it does | Expected result |
|---|---|---|
| `make up` | Builds and starts Order, Accounting, Kitchen, PostgreSQL instances and RabbitMQ; waits for HTTP health checks. | Three services respond, with RabbitMQ queues declared. |
| `make demo-happy` | Creates an order, waits for event-driven transitions, prints the events in **all three** databases. | Order **APPROVED**, Accounting **AUTHORIZED**, Kitchen **ACCEPTED**. |
| `make demo-compensation` | Creates a **new** order with `reject_kitchen=true`; Kitchen rejects it. | `TicketRejected` → `AuthorizationVoided` → `OrderCancelled`; final states **CANCELLED / VOIDED / REJECTED**. |
| `make demo-duplicate` | Runs a happy case, re-publishes the exact same `OrderCreated` integration notification (same `message_id`), then re-reads Accounting's events. | Accounting's event count does **not** increase; the Inbox already contains that ID. |
| `make demo-recovery` | Stops Kitchen, creates a new Order, then restarts Kitchen and waits for completion. | The durable RabbitMQ queue retains the event; the flow finishes **APPROVED** after restart. |
| `make inspect-order`, `make inspect-accounting`, `make inspect-kitchen` | Run SQL against **each service's own** PostgreSQL `events` table. | See different event types and independent Aggregate versions. |
| `make adminer` | Starts Adminer again if it was stopped (normally unnecessary). | Browser SQL UI at **http://localhost:8185**. |
| `make test` | Runs tests for both outcomes, duplicates, replay and handler boundaries (inside a container). | Green test report; no external broker needed for test logic. |
| `make reset` | Removes the stack and **all** its PostgreSQL/RabbitMQ volumes. | **Destroys the lab data.** |

Swagger API: **Order http://localhost:8231/docs**, **Accounting http://localhost:8232/docs**, **Kitchen http://localhost:8233/docs**. RabbitMQ Management: **http://localhost:15685** (`lab` / `lab`). The ports are different from the orchestration and CQRS stacks, but running only one stack at a time is still simpler for your computer's resources.

## Guided walkthrough: what actually happens when you run a demo?

### 1. Happy path: `make demo-happy`

The script in [`scripts/demo.py`](scripts/demo.py) sends `POST /orders` to the Order Service, prints a new `ORDER_ID`, waits until the Order reaches `APPROVED`, and then retrieves the events from `/events/{order_id}` **on each individual service**. It does not directly invoke Accounting or Kitchen.

1. **Order writes** `OrderCreated` in its own Event Store. Its Outbox contains `integration.order.created`, with the **same transaction**.
2. The Order Outbox relay publishes the integration event to RabbitMQ. `AccountingEventHandler` consumes it and calls the local `AuthorizeAccount` command; `process()` emits `AccountAuthorized`.
3. Accounting commits `AccountAuthorized`, the received `message_id` to `inbox`, and `integration.accounting.authorized` to `outbox` atomically.
4. `KitchenEventHandler` consumes the event, invokes `PrepareTicket`, and Kitchen emits `TicketAccepted`.
5. `OrderEventHandler` consumes `integration.kitchen.accepted`, invokes `ApproveOrder` on the Order Aggregate and persists `OrderApproved`.

Expected printed event sequence **per PostgreSQL database** (these are not global sequence numbers):

```text
order       status=APPROVED    events=['OrderCreated', 'OrderApproved']
accounting  status=AUTHORIZED  events=['AccountAuthorized']
kitchen     status=ACCEPTED    events=['TicketAccepted']
PASS: decentralized choreography reached APPROVED
```

The exact UUID and version numbers depend on this run; existing orders from previous demos remain in the database until `make reset`.

### 2. Compensation: `make demo-compensation`

Kitchen receives `PrepareTicket(reject=True)` and writes `TicketRejected` instead of `TicketAccepted`. **No orchestrator issues compensating commands.** The Accounting handler subscribes to the rejection and locally issues `VoidAuthorization`, generating `AuthorizationVoided`; Order receives that event and locally issues `CancelOrder`, generating `OrderCancelled`.

```text
OrderCreated → AccountAuthorized → TicketRejected
                                → AuthorizationVoided → OrderCancelled
```

The Order ends `CANCELLED`, Accounting `VOIDED`, Kitchen `REJECTED`. None of these is a database rollback: each compensation is a **new business event**. A new Order ID is generated, so earlier successful Orders are unaffected.

### 3. Duplicate message: `make demo-duplicate`

After a happy path, the script reads the original `OrderCreated` event's `event_id` and republishes the **same integration message ID**. The receiver (`accounting-db`) has already recorded that ID in its `inbox`, so its event history stays unchanged. The Inbox deduplication and the Aggregate event append are protected in one local transaction, not by an in-memory Python set.

**A different `message_id` containing the same business fact is not necessarily the same delivery:** the handler may run again, but `process(AuthorizeAccount)` sees an already authorized Account and generates no second `AccountAuthorized` event. The message ID is still registered in the Inbox. This distinction is tested in `tests/test_choreography.py`.

### 4. Recovery: `make demo-recovery`

The Make target stops Kitchen, creates an Order and lets Accounting produce `integration.accounting.authorized` while Kitchen is offline; the durable Kitchen queue was declared at startup and retains the event. The target restarts Kitchen, and the event handler resumes the workflow. **There is no Saga state machine to recover**: the component that resumes is the local event consumer. This is the benefit and challenge of choreography: progress is implicit in participant state and broker deliveries.

## Explore PostgreSQL with Adminer

Adminer starts automatically with `make up`. Open **http://localhost:8185**. Use **System = PostgreSQL**, **Username = demo**, **Password = demo**, **Database = events**, and select one **Server** at a time:

| Server | Which service owns it? | What to observe after demos |
|---|---|---|
| `order-db` | Order | `OrderCreated`, then `OrderApproved` or `OrderCancelled` |
| `accounting-db` | Accounting | `AccountAuthorized`; on rejected orders, `AuthorizationVoided` |
| `kitchen-db` | Kitchen | `TicketAccepted` or `TicketRejected` |

In Adminer, use **SQL command** (or the equivalent query view):

```sql
-- Choose one Order ID from the demo to isolate its stream.
SELECT aggregate_id, version, event_type, payload, occurred_at
FROM events ORDER BY occurred_at, version LIMIT 40;

-- Analogous to the ENTITIES metadata table in the snapshots slide.
SELECT aggregate_id, aggregate_type, version FROM aggregate_heads;

-- Idempotency: one row per processed integration message.
SELECT message_id, processed_at FROM inbox ORDER BY processed_at DESC LIMIT 20;

-- Durable publication: NULL means not yet confirmed sent to RabbitMQ.
SELECT outbox_id, routing_key, message_id, published_at
FROM outbox ORDER BY outbox_id DESC LIMIT 30;
```

**Do not enter `localhost` as the Adminer Server:** Adminer itself runs inside Docker. The `events` database name is identical in three containers, but their data and ownership are independent. Adminer cannot display one shared global Saga stream because there is none.

## Follow the source code, in execution order

| Responsibility | Source | Key function / class |
|---|---|---|
| HTTP Order creation | [`lab/api.py`](lab/api.py), [`lab/handlers.py`](lab/handlers.py) | `post_order()` → `create_order()` |
| Local domain commands and event creation | [`lab/domain.py`](lab/domain.py) | `CreateOrder`, `AuthorizeAccount`, `PrepareTicket`; `process(command, state)` |
| State reconstruction from historical events | [`lab/domain.py`](lab/domain.py) | `apply()` and `evolve()` |
| Local coordination | [`lab/application.py`](lab/application.py) | `AggregateApplicationService.execute()` |
| Event-specific subscriptions and local command mapping | [`lab/choreography_handlers.py`](lab/choreography_handlers.py) | `AccountingEventHandler`, `KitchenEventHandler`, `OrderEventHandler` |
| Atomic Event Store, stream head, Inbox, Outbox | [`lab/storage.py`](lab/storage.py) | `EventStore.execute()` |
| Broker bindings, ACK/NACK, publisher confirmations | [`lab/messaging.py`](lab/messaging.py) | `BINDINGS`, `MessageWorker` |
| Runnable scenarios and printed expectations | [`scripts/demo.py`](scripts/demo.py) | `--scenario happy/compensation/duplicate/...` |

The Event Store has a `UNIQUE(aggregate_id,version)` constraint and an `aggregate_heads` row locked with `SELECT ... FOR UPDATE`. That local serialization protects concurrent writes; it is **not** the same as Inbox-based message deduplication. The Outbox relay uses publisher confirms and only then marks a message published, which means crashes may cause **at-least-once** delivery; every subscriber therefore needs an Inbox.

## Connection to the lecture slides and other labs

- **Slide 25 (Choreography):** domain events are recorded in each local Event Store; subscribers receive **integration notifications** and decide local commands. Event handlers distribute the workflow across Accounting, Kitchen and Order.
- **Slides 27–28 (Event-Sourced participant, Orchestration):** the *participant's* event processing, Inbox, Outbox and replay are similar, but the inbound message is a **Saga command**, not a business event. Those slides also describe Richardson's alternative `SagaReplyRequestedEvent` pseudo-event for reliable replies. This choreography lab sends **no Saga replies** and needs no such pseudo-event.
- **Slides 29–30 (Event-Sourced orchestrator):** **not implemented here** by design. See [`event-sourced-saga-orchestration`](../event-sourced-saga-orchestration/) for the Saga stream, workflow decisions and reply deduplication.
- **CQRS extension:** [`event-sourced-cqrs-query-service`](../event-sourced-cqrs-query-service/) extends the **orchestration** lab (not this choreography lab), and uses Kafka + MongoDB for a separately projected Order History read model.

**Limitations:** This is a small deterministic teaching workflow. It does not model independent payments, real restaurants, temporal saga timeouts, concurrent cancellation requests, advanced dead-letter handling or externally distributed transactions. `reject_kitchen` is a demo switch. Event retention is provided by PostgreSQL; RabbitMQ queues are delivery infrastructure, not permanent event history. To avoid cycles, subscriptions are explicit rather than listening to `integration.#` indiscriminately.
