# Event-Sourced Saga Orchestration 

A **standalone, executable** extension of the Event Sourcing concepts in [Event-Sourced Orders](../event-sourced-orders/). This lab implements a Create Order Saga whose **participants and orchestrator are all event sourced**. Each service owns its **own PostgreSQL instance**; RabbitMQ carries durable commands and replies.

Unlike Event-Sourced Orders, which uses the Python `eventsourcing` library to teach an individual Aggregate, this example deliberately implements a **small explicit Event Store** using PostgreSQL and `psycopg`. This makes `process(command)`, `apply(event)`, the Saga event stream, and atomic Outbox/Inbox boundaries visible in code. **Each participant has its own Saga message handler** that translates a broker-level request into a local, typed Aggregate command; the Aggregate itself never interprets RabbitMQ message types. It does **not** pretend to reuse the `eventsourcing` framework internally.

## Architecture

```mermaid
flowchart LR
    Client[Client] --> Order[Order Service]
    Order --> ODB[(Order PostgreSQL Event Store)]
    Broker{{RabbitMQ topic exchange}}
    Order <-->|commands and replies| Broker
    Broker <--> Saga[Saga Orchestrator]
    Saga --> SDB[(Saga PostgreSQL Event Store)]
    Broker <--> Accounting[Accounting Service]
    Accounting --> ADB[(Accounting PostgreSQL Event Store)]
    Broker <--> Kitchen[Kitchen Service]
    Kitchen --> KDB[(Kitchen PostgreSQL Event Store)]
```

**Four services, four PostgreSQL instances.** No service queries or writes another service's database. Every instance contains its own `events`, `aggregate_heads`, `inbox` and `outbox` tables. The `Order`, `AccountAuthorization`, `KitchenTicket` and `SagaOrchestrator` are separate Aggregate streams. This is a simplified demonstration of domain/technical patterns, not a payment-processing system.

## Explicit Saga handlers versus local Aggregate commands

A **Saga command is not a domain event to append** and the Orchestrator cannot decide which event a participant should record. The Saga Orchestrator publishes a request such as `command.account.authorize` to RabbitMQ; the receiving service owns the decision.

```mermaid
sequenceDiagram
    participant S as Saga Orchestrator
    participant R as RabbitMQ
    participant H as AccountingSagaHandler
    participant A as AggregateApplicationService
    participant D as AccountAuthorization Aggregate
    participant P as Accounting PostgreSQL
    S->>R: command.account.authorize (message envelope)
    R->>H: Deliver message
    H->>A: AuthorizeAccount(order_id, amount) (local domain command)
    A->>P: Load + replay stream using apply(event)
    P-->>A: Current Aggregate state
    A->>D: process(AuthorizeAccount, state)
    D-->>A: AccountAuthorized (domain event decision)
    A->>P: Atomic transaction: AccountAuthorized event + Inbox + reply Outbox
    P-->>A: Commit
    A-->>H: Processed
    H-->>R: ACK inbound delivery
    P-->>R: Separate Outbox relay: reply.account.authorized
    R-->>S: Participant reply
```

**Follow the code in this order:**

1. [`lab/messaging.py`](lab/messaging.py): `MessageWorker` receives the broker envelope and calls `handle_delivery()`; it never calls an Aggregate directly.
2. [`lab/handlers.py`](lab/handlers.py): `handle_delivery()` routes the message to the service-specific adapter.
3. [`lab/saga_handlers.py`](lab/saga_handlers.py): `AccountingSagaHandler`, `KitchenSagaHandler` and `OrderSagaHandler` **translate Saga messages into local typed commands** (`AuthorizeAccount`, `PrepareTicket`, `ApproveOrder`, etc.). The `SagaOrchestratorHandler` separately consumes `order.created` and replies.
4. [`lab/application.py`](lab/application.py): `AggregateApplicationService` invokes the local decision and prepares the reply. **By default**, the Event Store commits **domain events + incoming Inbox ID + outgoing reply Outbox row** in one transaction. For `make demo-reply-pseudo-event`, Accounting instead commits **domain events (if any) + `SagaReplyRequestedEvent` + Inbox ID**; no `reply.account.*` Outbox row is created for that command.
5. [`lab/domain.py`](lab/domain.py): **`process(command, state)`** checks invariants and proposes **only domain events**; **`apply(role, state, event)`** is used to replay persisted events. Neither method sends messages. In the *optional pseudo-event demo*, the **application layer** (not `process()`) adds a `SagaReplyRequestedEvent` to the participant stream; `apply()` advances the stream version without altering domain fields.
6. [`lab/orchestration.py`](lab/orchestration.py): `advance_saga(message, saga_state)` runs the **Saga's own event-sourced state machine** and chooses the next participant command; it never modifies participant streams.
7. [`lab/storage.py`](lab/storage.py): locks the local stream, deduplicates deliveries, and appends events and Outbox entries in one PostgreSQL transaction. The actual RabbitMQ publishing happens **after commit**. In pseudo-event mode, `send_pending_reply_events()` acts as the **`SagaReplyRequestedEventHandler`**, scanning persisted technical events and recording its own publication checkpoint in `saga_reply_publications`.

For example, the orchestrator's `command.kitchen.prepare` is **not** persisted as `TicketAccepted`: `KitchenSagaHandler` first constructs `PrepareTicket`, and the Kitchen Aggregate's `process()` chooses **`TicketAccepted` or `TicketRejected`**. In **default Outbox mode**, if a valid, independently identified command causes **no new domain event** (e.g. the ticket is already decided), the Application Service still records a reply in the **Outbox**. In optional pseudo-event mode, it records a technical event instead. A redelivery of the **same** `message_id` is skipped by the Inbox, so neither another reply nor another domain event is created.

**Compare with the standalone [Event-Sourced Saga Choreography](../event-sourced-saga-choreography/) lab**: there, participants subscribe to business integration events, issue local commands and compensate without a central coordinator. This lab demonstrates **Orchestration**, with a fourth Event-Sourced service tracking the Saga's workflow. Event Sourcing is independent of that coordination choice.

## Start and run

Requirements: Docker Engine with Compose v2 and `make`. Run these commands from **this** directory. If you also opened the CQRS laboratory, stop it first: the two stacks intentionally reuse host ports.

```bash
make up
make demo-happy
make inspect-saga
make demo-compensation
make inspect-accounting
make demo-recovery
make demo-reply-pseudo-event  # optional comparison for slide 28
make test
make down
```

| Command | Observable result |
|---|---|
| `make demo-happy` | Order `APPROVED`, authorization `AUTHORIZED`, ticket `ACCEPTED`, Saga `COMPLETED`. |
| `make demo-compensation` | Kitchen rejects; accounting voids authorization; order becomes `CANCELLED`; Saga is `COMPENSATED`. |
| `make demo-recovery` | Stops Accounting, creates an order and lets the Saga persist its `AUTHORIZING` step; restarts the orchestrator, then starts Accounting so the in-flight Saga resumes. Then redelivers the **same** `OrderCreated` message and verifies the Saga stream did not grow. |
| **`make demo-reply-pseudo-event`** | **Slide 28's alternative implementation:** temporarily uses Accounting pseudo-events, pauses reply publication, proves the reply is durable in `events`, then recreates Accounting to resume from the stored events. Also tests duplicate `message_id` and a separate valid no-op command. Restores default Outbox mode when finished. |
| `make inspect-order` | Reads the Order Service event stream in **its own** PostgreSQL. |
| `make inspect-accounting` | Reads Accounting events: **normally only domain events**, but also `SagaReplyRequestedEvent` for orders run with the optional pseudo-event demo. Inspect `outbox` for default replies and `saga_reply_publications` for pseudo-event publisher checkpoints. |
| `make inspect-kitchen` | Reads Kitchen **domain events** (`TicketAccepted` / `TicketRejected`). Replies live in the `outbox` table, not the event stream. |
| `make inspect-saga` | Reads the Saga Orchestrator's `SagaOrchestratorCreated`, `SagaCommandRequested`, `SagaReplyReceived`, and terminal events. |
| `make test` | Executes pure decision and replay tests without requiring PostgreSQL or RabbitMQ. |
| `make reset` | **Deletes all lab data and Docker volumes.** |

Service Swagger UIs: [Order](http://localhost:8211/docs), [Accounting](http://localhost:8212/docs), [Kitchen](http://localhost:8213/docs), [Orchestrator](http://localhost:8214/docs). RabbitMQ Management: <http://localhost:15683> (`lab` / `lab`).

## Guided walkthrough: follow one Saga through four Event Stores

The scripts in [`scripts/demo.py`](scripts/demo.py) are **automated scenarios**, not interactive prompts. Each run prints a new Order ID, each service's current status, Aggregate version, and the **event types obtained from its `GET /events/{order_id}` endpoint**. The output tells you *what was persisted*, not merely that HTTP returned 200.

1. Run `make up` and `make demo-happy`. Wait for the final **`PASS: COMPLETED`** message. The Order is `APPROVED`, Accounting is `AUTHORIZED`, Kitchen is `ACCEPTED`, and the orchestrator is `COMPLETED`.
2. Run `make inspect-saga` and `make inspect-accounting`. The Saga's event stream records successive requests and replies; Accounting's **different PostgreSQL Event Store** contains `AccountAuthorized`, while its `outbox` table contains `reply.account.authorized`.
3. Run `make demo-compensation`. It requests a **Kitchen rejection**: the orchestrator sends compensation commands; Accounting moves to `VOIDED`, Order to `CANCELLED`, and the Saga to `COMPENSATED`. This is a *new Order ID*, not a rollback of the previous successful demonstration.
4. Run `make demo-recovery`. The Make target stops Accounting, starts a Saga that pauses at `AUTHORIZING`, restarts the orchestrator, and brings Accounting back. Recovery works because the orchestrator **replays its persisted Saga stream**; the script also sends a duplicate `OrderCreated` delivery to verify no extra Saga events are appended.
5. Use `make inspect-order`, `make inspect-kitchen`, and `make inspect-saga` to compare each service's event history. The service databases have **the same table names but contain different events** because each service owns its data.
6. Optionally run **`make demo-reply-pseudo-event`** to examine the *other* publication technique described on slide 28. This is a deliberately separate, temporary Accounting configuration; the normal happy/compensation demos and the CQRS lab continue using Outbox replies.

**Read the implementation in execution order:** [`lab/messaging.py`](lab/messaging.py) (durable RabbitMQ delivery) → [`lab/handlers.py`](lab/handlers.py) (routing) → [`lab/saga_handlers.py`](lab/saga_handlers.py) (participant-specific message-to-command translation) → [`lab/application.py`](lab/application.py) (application coordination) → [`lab/domain.py`](lab/domain.py) (`process(command)` decides, `apply()` reconstructs) → [`lab/storage.py`](lab/storage.py) (append events, Inbox and Outbox atomically). On the orchestrator side [`lab/orchestration.py`](lab/orchestration.py) makes workflow decisions. **This lab uses `psycopg` plus an explicit educational Event Store, not the Python `eventsourcing` package used in the preceding lab.**

### Inspect each PostgreSQL Event Store with Adminer

An optional Adminer service is now included for SQL exploration. It is **not** started by `make up`; start it when you need the database UI:

```bash
make adminer
```

Open **<http://localhost:8183>** and choose **PostgreSQL**. Use **Username:** `demo`, **Password:** `demo`, **Database:** `events`. Change the **Server** field to select the database you want:

| Adminer Server | Owner | Useful contents |
|---|---|---|
| `order-db` | Order Service | `OrderCreated`, `OrderApproved`, or `OrderCancelled` |
| `accounting-db` | Accounting Service | Default: domain events plus Saga replies in `outbox`. Optional slide-28 demo: `SagaReplyRequestedEvent` in `events`, delivery checkpoint in `saga_reply_publications`. |
| `kitchen-db` | Kitchen Service | Domain events: `TicketAccepted` / `TicketRejected`; Saga replies in `outbox` |
| `saga-db` | Saga Orchestrator | `SagaOrchestratorCreated`, requests, replies, completion/compensation |

After login, open **SQL command** and run the following separately for each Server:

```sql
-- Per-Aggregate stream and event sequence.
SELECT aggregate_id, version, event_type, payload
FROM events ORDER BY occurred_at, version LIMIT 100;

-- Current Aggregate metadata: analogous to ENTITIES in the slides.
SELECT aggregate_id, aggregate_type, version FROM aggregate_heads;

-- Received message IDs already processed; why duplicate deliveries are safe.
SELECT message_id, processed_at FROM inbox ORDER BY processed_at DESC LIMIT 20;

-- Messages waiting to be published, or already sent to RabbitMQ.
SELECT outbox_id, routing_key, published_at FROM outbox ORDER BY outbox_id DESC LIMIT 30;

-- In the DEFAULT mode, replies are in the Outbox.
SELECT routing_key, payload, published_at FROM outbox
WHERE routing_key LIKE 'reply.%' ORDER BY outbox_id DESC LIMIT 20;

-- OPTIONAL pseudo-event mode: committed reply intents and publisher checkpoints.
SELECT e.aggregate_id, e.version, e.event_type,
       e.payload->>'causation_message_id' AS incoming_message_id,
       e.payload->'reply'->>'message_id' AS outgoing_reply_id,
       p.published_at
FROM events e
LEFT JOIN saga_reply_publications p ON p.event_id = e.event_id
WHERE e.event_type = 'SagaReplyRequestedEvent'
ORDER BY e.occurred_at DESC, e.version DESC LIMIT 20;
```

Adminer runs inside Docker, so **do not use `localhost`** in its Server field. The four PostgreSQL services are not published as host database ports; the Compose service names above are how Adminer reaches them. The `aggregate_heads.version` column tracks the latest stream version and is used with a row lock; `events.version` tracks every individual event, and `inbox.message_id` is for message deduplication (a different concern from concurrency).

**Two supported strategies.** By default, **the participant uses Transactional Outbox**: it commits the business event (if any), the incoming `message_id` in `inbox`, and the outgoing reply in `outbox` atomically. **The optional slide-28 demonstration uses Richardson's pseudo-event alternative**: Accounting persists `SagaReplyRequestedEvent` in its Event Store instead of a `reply.*` Outbox message, and an Event Store subscriber publishes the reply later. This still works when the command produces no business event. Neither approach requires the *orchestrator* to use Event Sourcing; its persistence choice is independent.

## Optional slide 28 demo: Saga replies as Event Store pseudo-events

**Learning goal:** distinguish **a domain event** (`AccountAuthorized`) from **a technical reply-request event** (`SagaReplyRequestedEvent`). Both can be persisted in the Accounting participant's local Event Store, but they have different producers and meanings. The `AccountAuthorization` Aggregate's `process(AuthorizeAccount)` produces **only** the domain event; `AggregateApplicationService` creates the pseudo-event to reliably remember the Saga reply.

### Compare the two architectures

| | Default: Transactional Outbox | Optional: Event Store pseudo-event (Richardson) |
|---|---|---|
| Reply intent is written to | `outbox` in Accounting PostgreSQL | `events` as `SagaReplyRequestedEvent` in Accounting PostgreSQL |
| Business event | `AccountAuthorized`, when state changes | Same `AccountAuthorized` |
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
    S->>B: command.account.authorize (message_id=m1)
    B->>H: Saga command m1
    H->>A: AuthorizeAccount (local command)
    A->>A: process(command) -> AccountAuthorized
    A->>P: One transaction: domain event + SagaReplyRequestedEvent + inbox(m1)
    P-->>A: COMMIT
    H-->>B: ACK inbound command
    Note over E,P: Demo initially pauses event publisher
    E->>P: Scan unpublished SagaReplyRequestedEvent
    P-->>E: Persisted reply envelope
    E->>B: Publish reply.account.authorized with confirmation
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
2. **Create an Order** (a new ID is printed) and wait for Accounting's Event Store to contain **`AccountAuthorized` and `SagaReplyRequestedEvent`** in versions 1 and 2. The Saga Orchestrator remains in **`AUTHORIZING`**: without publication there is no authorization reply to advance the Saga. This demonstrates why persisting the reply intent protects it against a process crash.
3. **Redeliver the identical command** with the same `message_id`: Accounting's Inbox skips it, so the event stream still contains exactly **two events**. Then send a **new message ID** requesting an already-authorized Account. `process()` generates **no additional `AccountAuthorized`**, but the application commits a **second `SagaReplyRequestedEvent`** at version 3. Two reply intents are now waiting in the Event Store.
4. **Restart Accounting with the publisher enabled.** The event handler scans stored pseudo-events, publishes both replies with RabbitMQ confirmations, and writes their checkpoints to `saga_reply_publications`. The orchestrator accepts the reply appropriate to its current step; extra/out-of-step replies do not advance the Saga again. Kitchen and Order complete the happy path; the script prints **`PASS: restarted event handler published all pending Saga replies`**.
5. **Restore normal operation:** the Make target automatically recreates Accounting in default `SAGA_REPLY_MODE=outbox` on exit (including failure). Existing committed pseudo-events/checkpoints remain available to inspect. Ordinary `make demo-happy` continues using Outbox, and the standalone CQRS lab is **not modified**.

Expected key observations (actual generated Order ID varies):

```text
PASS: AccountAuthorized + SagaReplyRequestedEvent committed in Accounting's Event Store
PASS: Saga is still AUTHORIZING because the pseudo-event reply publisher is OFF
PASS: identical message_id ignored by Accounting Inbox
PASS: new valid no-op command persisted its reply intent without a new domain event
PASS: restarted event handler published all pending Saga replies
PASS: Saga completed and duplicate/out-of-step replies did not advance it twice
```

### Explore the actual persisted data in Adminer

Run `make adminer`, open **<http://localhost:8183>**, choose **PostgreSQL**, Server **`accounting-db`**, Database **`events`**, User/Password **`demo` / `demo`**. In the **SQL command** screen, replace `<ORDER_ID>` with the Order ID printed by the demo:

```sql
-- The authoritative Accounting stream: ONE business event and TWO reply intents.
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

-- Join the causation IDs to Inbox to inspect ONLY this order's two
-- distinct processed commands (the duplicate did not create a third row).
SELECT DISTINCT i.message_id, i.processed_at
FROM inbox i
JOIN events e ON (e.payload->>'causation_message_id')::uuid = i.message_id
WHERE e.aggregate_id = '<ORDER_ID>' AND e.event_type = 'SagaReplyRequestedEvent'
ORDER BY i.processed_at;
```

You should find **three events** for the example Order (versions `1`, `2`, `3`), exactly **two** pseudo-events with non-NULL publication timestamps, **zero matching `reply.%` Outbox rows**, and two processed command IDs in Accounting's Inbox for this Order. If `published_at` is still NULL, inspect `docker compose logs accounting` for the publisher's error/retry messages; the durable event remains available for recovery.

### Read the code and understand failure semantics

The toggle lives in [`lab/application.py`](lab/application.py): `SAGA_REPLY_MODE=outbox` (default) appends `decision.messages`; `SAGA_REPLY_MODE=pseudo-event` appends `SagaReplyRequestedEvent` into `decision.events`. The event contains a complete reply envelope plus `causation_message_id`. [`lab/storage.py`](lab/storage.py) inserts it **in the same PostgreSQL transaction** as the Aggregate's domain events and the Inbox marker. [`lab/messaging.py`](lab/messaging.py) runs the asynchronous event handler: it calls `send_pending_reply_events()` to read committed pseudo-events and records publication confirmations in `saga_reply_publications`.

If the handler crashes **before** publishing, the event is still present and the next process retries it. If the broker confirms but the process crashes **before recording** the checkpoint, the handler may publish the reply again: therefore the delivery semantics are **at least once, not exactly once**. The Saga Orchestrator's own Inbox prevents the duplicate message from changing its state twice. The technical event is intentionally included in the stream to illustrate the slide's technique; production systems should explicitly choose whether such transport-oriented events belong in their domain stream or whether an independent Outbox is preferable.

**Scope:** only Accounting is switched to pseudo-events in this example, to make the alternative easy to observe. Kitchen and Order remain on the Outbox strategy; the Saga Orchestrator remains Event-Sourced independently. This is a pedagogical toggle, **not a mixed-strategy architecture recommendation**.

## Business workflow: successful and compensating Saga

The sequence below shows the **default Transactional Outbox path**. The optional pseudo-event demonstration changes only Accounting's reply persistence and publication mechanism, not the business Saga steps.

```mermaid
sequenceDiagram
    participant User
    participant O as Order Service
    participant S as Saga Orchestrator
    participant A as Accounting Service
    participant K as Kitchen Service
    User->>O: POST /orders
    O->>O: Append OrderCreated and outbox record atomically
    O-->>S: order.created
    S->>S: Append SagaOrchestratorCreated and SagaCommandRequested
    S->>A: command.account.authorize
    A->>A: Append AccountAuthorized + Inbox ID + reply Outbox atomically
    A-->>S: reply.account.authorized
    S->>K: command.kitchen.prepare
    alt Kitchen accepts
        K-->>S: reply.kitchen.accepted
        S->>O: command.order.approve
        O-->>S: reply.order.approved
        S->>S: Append SagaCompleted
    else Kitchen rejects
        K-->>S: reply.kitchen.rejected
        S->>A: command.account.void
        A-->>S: reply.account.voided
        S->>O: command.order.cancel
        O-->>S: reply.order.cancelled
        S->>S: Append SagaCompensated
    end
```

Messages are **not** sent from inside the database transaction. A command decision appends Saga events and an Outbox message in the same transaction. An Outbox relay publishes to RabbitMQ with publisher confirmations and only then marks the row published. Because a crash can occur after publish but before marking, **at-least-once delivery and duplicates are expected**.

Every inbound message is deduplicated in the receiver's PostgreSQL `inbox` **in the same transaction as its new events and outgoing reply intent**. By default, a newly identified valid command can create an **Outbox reply even when `process()` produces no new business event**; in optional mode it creates `SagaReplyRequestedEvent`. A delivery with an **already processed message ID** is discarded before domain processing; it does not create another reply. **By default**, domain event streams contain only domain and orchestrator state events, not transport acknowledgements. The optional slide-28 demo deliberately includes a technical `SagaReplyRequestedEvent` to illustrate the alternative pattern.

## Event-sourced Saga state

The Saga stream ID is deterministic: `saga:<order_id>`. A successful sequence looks like:

```text
SagaOrchestratorCreated
SagaCommandRequested (AUTHORIZING)
SagaReplyReceived (reply.account.authorized)
SagaCommandRequested (TICKETING)
SagaReplyReceived (reply.kitchen.accepted)
SagaCommandRequested (APPROVING)
SagaReplyReceived (reply.order.approved)
SagaCompleted
```

The orchestrator does not store a mutable `saga.status` as its authoritative state. On `GET /sagas/{order_id}`, it **replays its own event stream** using `evolve("orchestrator", events)` to derive current `status` and `step`. Order, Accounting, and Kitchen likewise reconstruct their own state from local streams.

```mermaid
flowchart LR
    Delivery[Command or reply] --> Inbox[Check Inbox and lock local stream]
    Inbox --> Decide[process: validate state and decide events]
    Decide --> LocalTx[(One PostgreSQL transaction)]
    LocalTx --> Events[Append events with stream versions]
    LocalTx --> Outbox[Persist outgoing intents]
    Outbox --> Relay[Publish and confirm via RabbitMQ]
    Events --> Replay[apply / evolve from event stream]
```

The stream uses a unique `(aggregate_id, version)` constraint and a locked local `aggregate_heads` record to serialize concurrent updates. This is distinct from the **explicit expected-version optimistic locking** demonstrated by Example 02; both protect stream consistency.

## How this matches the course slides

| Slide in the 44-slide Chapter 5 deck | Implementation |
|---|---|
| 24, 26, Saga with Event Sourcing | Each participant and the orchestrator persists events in a separate PostgreSQL. |
| 25, Choreography | See the [separate runnable lab](../event-sourced-saga-choreography/); this lab deliberately uses Orchestration. |
| 27, Event-sourced participant | Accounting/Kitchen process local Aggregate commands, persist domain events, and record replies atomically in their local Outbox. |
| 28, Idempotence and Richardson pseudo-events | **Both implementations are runnable:** default Inbox + Transactional Outbox; `make demo-reply-pseudo-event` records `SagaReplyRequestedEvent` in Accounting's Event Store and publishes replies with a checkpointed event handler. |
| 29, Event-sourced orchestrator | Replay `SagaOrchestratorCreated`, `SagaCommandRequested`, replies, and terminal events. |
| 30, Reliable commands and replies | Atomic Outbox and deduplicated replies (not exactly-once transport). |

## Code map

| Concern | Source |
|---|---|
| Local typed Aggregate commands, `process()` and `apply()` / replay | [`lab/domain.py`](lab/domain.py) |
| Individual participant Saga handlers and wire-command translation | [`lab/saga_handlers.py`](lab/saga_handlers.py) |
| Local command application, Outbox **or** pseudo-event reply strategy | [`lab/application.py`](lab/application.py) |
| Event-sourced Saga state machine and outgoing commands | [`lab/orchestration.py`](lab/orchestration.py) |
| Local stream version, atomic Inbox/Outbox, pseudo-event publisher checkpoint | [`lab/storage.py`](lab/storage.py) |
| RabbitMQ publisher, durable consumer and optional `SagaReplyRequestedEventHandler` | [`lab/messaging.py`](lab/messaging.py) |
| HTTP Order creation and inbound message dispatch | [`lab/handlers.py`](lab/handlers.py) |
| REST adapters, service ownership | [`lab/api.py`](lab/api.py) |
| Happy, compensation, recovery, and pseudo-event publication demos | [`scripts/demo.py`](scripts/demo.py) |

## Important boundaries and limitations

- RabbitMQ routes commands and replies; it **is not** an Event Store. Event history resides in each service's own PostgreSQL.
- The workflow intentionally has a single Saga per order and no overlapping Cancel Saga; concurrency isolation anomalies remain the focus of Chapter 4's separate Saga Isolation lab.
- The Saga laboratory publishes selected **integration notifications** from its durable Outbox; they are unused here but become the source for the external Kafka-driven Order History Service in [Event-Sourced CQRS Query Service](../event-sourced-cqrs-query-service/).
- These labs assume demo-only trust within the Docker network: internal admin/requeue endpoints are **not production access controls**. There is no production dead-letter policy, timeouts-based compensation, or external payment integration.
- Run one stack at a time, because Examples 03 and 04 intentionally reuse service ports 8211–8214 and RabbitMQ Management 15683.
