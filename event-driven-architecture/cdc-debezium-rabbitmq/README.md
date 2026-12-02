# PostgreSQL CDC with Debezium, Kafka and RabbitMQ

A runnable **FastAPI + PostgreSQL + Debezium + Kafka + RabbitMQ** integration laboratory with **Hexagonal (Ports & Adapters) Architecture** in the Python components. It contrasts raw row-level CDC with explicit business Integration Events. A bridge forwards selected Kafka events to RabbitMQ, where an independent **SQLite Audit Inbox** records deliveries.

This is the second independent lab in [Chapter 5 - Event-Driven Architecture](../README.md). It builds on **Chapter 4 Transactional Outbox** concepts without repeating the earlier publisher implementation. The authoritative order state remains in PostgreSQL; **this is not Event Sourcing**. MongoDB is deliberately **not** part of this lab.

## What to learn

- Separate **row-level changes** (`INSERT`, `UPDATE`) from explicitly chosen **business Integration Events**.
- Persist an order and its outgoing event intent in **one local PostgreSQL transaction**.
- Use **Debezium logical decoding** to stream committed changes and route Outbox events.
- Understand **Kafka topic/offset** versus **RabbitMQ topic exchange/queue** semantics.
- Observe the bridge, **at-least-once forwarding**, persistent Inbox deduplication and dead-letter handling.
- Identify the Domain, Application, Ports and Adapters in the Order API and message bridge.

## Guided walkthrough

Run all commands from `event-driven-architecture/cdc-debezium-rabbitmq/`.
Requirements: Docker with Compose, Make, Python 3 and curl. Allow several GB of RAM for PostgreSQL, Kafka, Connect, RabbitMQ and the application containers. Stop other labs first. The walkthrough assumes a fresh database and empty application topics; if you already ran the lab, use new order IDs and filter messages by ID, or reset the lab as described below.

### Step 1 — Start the infrastructure

```bash
make up
docker compose ps
```

This starts PostgreSQL (with logical WAL enabled), the Order API, Kafka, Kafka Connect, the Kafka-to-RabbitMQ bridge, RabbitMQ, Audit, Adminer and Kafka UI. The one-shot `topics` container creates the two application topics with three partitions each; its successful exit is normal. PostgreSQL initializes `orders`, `outbox_events` and both publications from [`db/001_schema.sql`](db/001_schema.sql) when the database volume is first created.

Open the interfaces now; no separate UI startup is needed:

| Interface | URL | What to use it for |
|---|---|---|
| Swagger UI | <http://localhost:8004/docs> | Create and approve orders through the application |
| Adminer | <http://localhost:8084> | Inspect PostgreSQL current state and Outbox |
| Kafka UI (Kafbat) | <http://localhost:8086> | Inspect topics, messages, Connect and consumer groups |
| Kafka Connect REST | <http://localhost:18083/connectors> | List registered connectors as JSON |
| RabbitMQ Management | <http://localhost:15675> | Inspect exchanges, queues, deliveries and dead letters (`student` / `student`) |

For Adminer select **PostgreSQL**, Server `postgres`, Username `demo`, Password `demo`, Database `orders`. Use the Docker service name `postgres`, not `localhost`. Click `orders` and `outbox_events` → **Select data**. On a fresh database both tables are empty.

Kafka clients inside Compose use `kafka:19092`; host clients use `localhost:29094`. Kafka UI runs inside Compose and already knows the internal Kafka and Connect addresses.

### Step 2 — Register and verify both Debezium connectors

Starting Kafka Connect starts a worker; it does not by itself tell Debezium which database tables to capture. Register the two connectors before creating any orders:

```bash
make register
make status
make slots
```

`make register` waits for Connect REST, registers the JSON configurations if absent, and waits for both connectors and their tasks to reach `RUNNING`. Repeating it preserves existing configurations and offsets; it is not a reset. Initial snapshots may still be completing even when a task is `RUNNING`. On a fresh, empty database there is no business history to snapshot. Before creating the first order, check `docker compose logs connect` for snapshot completion and streaming startup for both connectors if you want to observe the streamed `c` and `u` operations exactly as shown below.

Open **Kafka UI → Kafka Connect**, select `debezium` and inspect `orders-raw` and `orders-outbox`. Both connector tasks should be running. If not, inspect `docker compose logs connect` and rerun `make status` before proceeding. The connector definitions are in [`connector/orders-raw.json`](connector/orders-raw.json) and [`connector/outbox-postgres.json`](connector/outbox-postgres.json).

### Step 3 — Identify the Kafka topics before producing data

Open **Kafka UI → Topics**, or run:

```bash
make kafka-topics
```

There are two application topics and several infrastructure topics. Do not confuse their roles:

| Topic | Created/used by | Meaning |
|---|---|---|
| `cdc_orders.public.orders` | Topic initializer; `orders-raw` writes records | Raw database changes; generated topic name follows `<topic.prefix>.<schema>.<table>` |
| `orders.integration` | Topic initializer; `orders-outbox` writes routed records | Explicit business events from the Outbox Event Router |
| `connect.configs` | Kafka Connect | Internal connector configurations |
| `connect.offsets` | Kafka Connect | Internal source progress, including Debezium's position |
| `connect.status` | Kafka Connect | Internal connector and task status |
| `__consumer_offsets` | Kafka broker | Kafka consumer-group offsets (may be hidden by the UI) |

The `connect.*` topics are technical state, not application events. Kafka Connect's worker group is `cdc-connect`; the bridge uses the separate consumer group `orders-to-rabbit-bridge`. Do not manually publish to or delete internal topics. The application topics are the only ones needed for the following experiments. Kafka UI may hide internal topics by default; enable their display only if you want to inspect the infrastructure.

The `cdc_orders` prefix is a Debezium configuration (`topic.prefix`), not the name of a database table. For the other connector, `cdc_outbox` identifies its source, but the Outbox Event Router overrides the output topic to `orders.integration`.

### Step 4 — Create an order through the API: observe both event paths

In Swagger UI open **POST /orders → Try it out**, enter the following body and click **Execute**:

```json
{"amount": 42.50}
```

Alternatively, run `make create` instead of Swagger (do not execute both unless you want two orders). Expect HTTP 201 and a business event with this shape (IDs and timestamp are generated):

```json
{
  "eventId": "<event-uuid>",
  "type": "OrderCreated",
  "orderId": "<order-uuid>",
  "amount": 42.5,
  "status": "CREATED",
  "occurredAt": "<ISO-8601 timestamp>"
}
```

Copy `orderId` and `eventId`. Use them to follow the same action across all components. Allow a short time for asynchronous capture and forwarding; refresh the UIs if records have not appeared yet.

**4a. PostgreSQL — one transaction, two writes.** In Adminer refresh `orders` → **Select data** and locate the row by `id`. Its status is `CREATED`. Refresh `outbox_events` and find the row with the same `aggregate_id` and `event_type = OrderCreated`. The row's `payload` contains the business event. These writes are committed together; the API does not directly publish to Kafka or RabbitMQ.

CLI equivalents:

```bash
make orders
make outbox
```

For a direct SQL view use Adminer's **SQL command**:

```sql
SELECT id, amount, status FROM orders ORDER BY created_at;
SELECT event_id, aggregate_id, event_type, payload
FROM outbox_events ORDER BY created_at;
```

**4b. Kafka — raw CDC record.** In Kafka UI open **Topics → cdc_orders.public.orders → Messages**. Load messages from the beginning across partitions. Find the record with the copied order ID. Inspect its key, partition, offset and JSON value. A normal streamed INSERT has `op: "c"`, `before: null`, and `after` containing the row (including `id` and `status`). The envelope also includes source metadata and timestamps. A snapshot record instead uses `op: "r"` (read). The raw key is a JSON object representing the table's primary key; the raw numeric encoding need not match the REST JSON.

**4c. Kafka — business Integration Event.** Open **Topics → orders.integration → Messages**. Find the record keyed by the order ID. Its value has the business event shape returned by the API, rather than a Debezium `before`/`after` envelope. The Outbox Event Router uses `aggregate_id` as the key and extracts the Outbox payload; `eventType` is also placed in a header. Compare the event ID with the Outbox row. The router does not infer a business event from a change to `orders`.

CLI alternatives (on a fresh lab these read one record per topic):

```bash
make raw COUNT=1
make integration COUNT=1
```

Both commands read from the beginning, not necessarily the most recent record, and time out if the requested records are unavailable. In later experiments use Kafka UI to filter by the specific order ID; offsets are local to partitions and cannot establish a global order across partitions or topics.

**4d. RabbitMQ and Audit — observe downstream delivery.** Open RabbitMQ Management → **Exchanges → orders.events** and inspect the bindings to `audit.orders`. Open **Queues and Streams → audit.orders** to see its consumer. The queue may already be empty because Audit consumes and ACKs quickly; this is normal. Use Kafka UI → **Consumer Groups → orders-to-rabbit-bridge** to see the bridge's progress and run:

```bash
make audit
```

Find `OrderCreated` with the same `eventId` and `orderId`. Audit persists a unique event ID in its own SQLite database, not in the Order PostgreSQL database. The raw CDC topic is never forwarded to RabbitMQ.

### Step 5 — Direct SQL UPDATE: observe raw CDC only

In Adminer use **SQL command** to change the order directly. Replace `YOUR_ORDER_ID` with the ID from Step 4:

```sql
UPDATE orders SET status = 'APPROVED'
WHERE id = 'YOUR_ORDER_ID' AND status = 'CREATED';
```

On a fresh run with exactly one created order, `make db-update` is an alternative (it updates the most recently created order still in `CREATED` state).

Refresh Adminer and Kafka UI. In `orders`, the status changes to `APPROVED`; `outbox_events` still contains only `OrderCreated` for this ID. In `cdc_orders.public.orders` find an additional record with `op: "u"` and `after.status: "APPROVED"`. The `before` image may be incomplete with PostgreSQL's default replica identity. In `orders.integration` there is **no new `OrderApproved`** for this ID, and `make audit` still lists only the original business event for it. Wait for the raw update to arrive before comparing the integration stream.

**Why?** The direct SQL statement bypassed the application and its Outbox logic. Debezium captures the committed row change, but does not know the business meaning of the update.

### Step 6 — Approve a fresh order through the API: compare with Step 5

Create a **new** order through Swagger or `make create`. Copy the new `orderId` (not the already-approved ID from Step 5). In Swagger open **POST /orders/{order_id}/approve → Try it out**, paste the new ID and execute. Alternatively run:

```bash
make approve ORDER_ID=YOUR_NEW_ORDER_ID
```

Expect HTTP 200 and an `OrderApproved` event containing the new order ID, a new event ID and `status: "APPROVED"`. An order that has already been approved cannot be approved again; the API returns HTTP 409.

Repeat the same four inspections. The second order has two Outbox records (`OrderCreated`, `OrderApproved`), two raw CDC operations (`c`, `u` for streamed changes), and two integration events. Both business events should eventually appear in Audit. Use `make orders`, `make outbox` and `make audit` for CLI inspection.

| Action | `orders` | `outbox_events` | Raw CDC | Business event |
|---|---|---|---|---|
| API create | INSERT | INSERT | `c` | `OrderCreated` |
| Direct SQL update | UPDATE | No new row | `u` | None |
| API approve | UPDATE | INSERT | `u` | `OrderApproved` |

On a clean run with exactly these actions, expect two current-state order rows, four streamed raw CDC records, three Outbox records, three integration records and three distinct Audit event IDs after processing catches up. The key distinction is **CDC reports storage changes; the application records business intent in the Outbox**. This is Transactional Outbox + CDC, not Event Sourcing: `orders` remains the authoritative state.

### Step 7 — Observe forwarding, acknowledgements and dead letters

In another terminal run `make logs` (Ctrl+C stops the log viewer, not the containers). The bridge publishes to `orders.events` using `order.created` or `order.approved`, waits for a RabbitMQ publisher confirmation and only then commits its Kafka consumer offset. Audit stores a unique `eventId` before ACKing the message. A crash between confirmation and offset commit may cause redelivery; the persistent Inbox suppresses duplicate local records.

To observe rejection of malformed messages:

```bash
make poison
make dlq
```

Refresh RabbitMQ → **Queues and Streams → audit.orders.dlq**. After processing, the dead-letter queue contains the intentionally malformed message (the count increases by one each time). This message was injected directly into RabbitMQ for the exercise; it was not produced by Debezium or Kafka. Do not use the normal audit queue's **Get messages** feature while the consumer is running: it can compete with Audit for deliveries.

### Step 8 — Stop or reset the lab

```bash
make down
```

This stops the stack without deleting the data volumes. `make test` runs the offline unit/contract tests. To repeat from a completely empty database and Kafka cluster, use `make reset` **only if you no longer need the lab data**: it deletes PostgreSQL, Kafka (including connector offsets), RabbitMQ and Audit volumes.

**Upgrading an existing local lab:** the Connect worker now uses `connect.configs`, `connect.offsets` and `connect.status`. If your existing Kafka volume contains the previous Connect metadata topics, a normal restart does not migrate those configurations or source offsets. For a disposable classroom environment, back up any data you want to retain, run `make reset`, then follow Steps 1–2. Do not reset a database or Kafka cluster containing data you need to keep.

## Architecture reference

### Dual CDC pipeline


```mermaid
flowchart LR
    API["Order API"] --> TX["One local SQL transaction"]
    SQL["Direct SQL UPDATE"] -->|"updates orders only"| ORD

    subgraph PG["PostgreSQL - authoritative current state and Outbox"]
        direction TB
        ORD[("public.orders<br/>current-state rows")]
        OUT[("public.outbox_events<br/>publication intents")]
    end
    TX -->|"persist order state"| ORD
    TX -->|"persist selected business event intent"| OUT

    subgraph RAW["Path A - RAW CDC: database changes"]
        direction LR
        DR["Debezium orders-raw<br/>raw_orders_slot"]
        KR[("Kafka<br/>cdc_orders.public.orders")]
        DR -->|"change envelope: INSERT or UPDATE"| KR
    end

    subgraph EVENTS["Path B - INTEGRATION EVENTS: business facts"]
        direction LR
        DE["Debezium orders-outbox<br/>integration_outbox_slot"]
        SMT["Outbox Event Router SMT"]
        KE[("Kafka<br/>orders.integration")]
        BR["Kafka to RabbitMQ bridge"]
        EX["RabbitMQ topic exchange<br/>orders.events"]
        Q["Queue: audit.orders"]
        AUD[("Audit consumer<br/>SQLite Inbox")]
        DE --> SMT -->|"OrderCreated / OrderApproved"| KE
        KE --> BR --> EX --> Q --> AUD
    end

    ORD -->|"WAL via pgoutput"| DR
    OUT -->|"WAL via pgoutput"| DE

    classDef source fill:#edf5ff,stroke:#427cc7,color:#163b66
    classDef raw fill:#fff0db,stroke:#c07b28,color:#75470f
    classDef integration fill:#e5f6eb,stroke:#429268,color:#17533b
    classDef stream fill:#f2ebff,stroke:#8260ba,color:#4e3479
    class API,TX,SQL,ORD,OUT source
    class DR,KR raw
    class DE,SMT,BR,EX,Q,AUD integration
    class KE stream
```

**Two different event semantics:** `orders-raw` reads changes to `public.orders` and produces **storage-level CDC records** (`INSERT` / `UPDATE`). `orders-outbox` reads `public.outbox_events`, applies Debezium's **Outbox Event Router**, and emits **selected business integration events**. The two connectors use different PostgreSQL publications and replication slots, but both stream committed WAL changes from the same database.

**How to read the diagram:** `make create` writes an Order row and its Outbox intent in **one local transaction**, so both paths receive data. `make db-update` updates **only** `orders`, so only the raw CDC path receives a new event. RabbitMQ and the SQLite Audit Inbox receive **only integration events** forwarded from `orders.integration`; the raw CDC topic is not bridged.

### Message topology

```mermaid
flowchart LR
  KP[Kafka orders.integration] -->|consumer group: orders-to-rabbit-bridge| BR[Bridge]
  BR -->|publisher connection + channel| X[RabbitMQ orders.events - topic exchange]
  X -->|order.created / order.approved| Q[audit.orders]
  Q -->|consumer channel, ACK after commit| A[Audit Inbox]
  Q -.->|NACK without requeue| DLX[orders.dlx - direct]
  DLX --> DLQ[audit.orders.dlq]
```

| Layer | Name | Role |
|---|---|---|
| Raw CDC connector | `orders-raw` | Reads only `public.orders` |
| Raw CDC Kafka topic | `cdc_orders.public.orders` | `op`, `before`, `after`: database facts |
| Outbox connector | `orders-outbox` | Reads only `public.outbox_events`; Event Router SMT |
| Integration Kafka topic | `orders.integration` | `OrderCreated` / `OrderApproved` business contracts |
| Kafka consumer group | `orders-to-rabbit-bridge` | Commits offsets after RabbitMQ publisher confirm |
| RabbitMQ topic exchange | `orders.events` | Routing keys `order.created`, `order.approved` |
| RabbitMQ queue | `audit.orders` | One downstream subscriber |
| RabbitMQ DLX + DLQ | `orders.dlx`, `audit.orders.dlq` | Reject malformed messages |
| Audit Inbox | `/audit_data/audit.sqlite3` | **Separate local data store**, dedupe by `eventId` |

*Only the RabbitMQ queue receives deliveries; a topic exchange routes messages and does not itself act as a queue.* The bridge and Audit consumer each have their own AMQP connection and channel. A Kafka consumer group is a different concept from an AMQP channel.

### Sequence diagram: business event delivery

```mermaid
sequenceDiagram
    participant C as Client
    participant O as Order API
    participant P as PostgreSQL
    participant D as Debezium Connect
    participant K as Kafka
    participant B as Bridge
    participant R as RabbitMQ
    participant A as Audit Inbox
    C->>O: CreateOrder
    O->>P: BEGIN transaction
    O->>P: INSERT order and Outbox event
    O->>P: COMMIT
    P-->>D: Committed WAL changes
    D->>K: Raw CDC event and routed Outbox event
    K-->>B: Integration event
    B->>R: Publish with confirm
    R-->>B: Publisher confirmed
    B->>K: Commit Kafka offset
    R->>A: Deliver audit message
    A->>A: Persist unique eventId
    A-->>R: ACK after local commit
```

## What is the replication slot doing?

`postgres` uses the standard built-in **`pgoutput`** decoding plugin (no `wal2json` installation or output-plugin allowlist configuration). A PostgreSQL **publication** selects which tables have changes available for replication. A **replication slot** remembers the WAL position required by its connector and prevents PostgreSQL from discarding WAL still needed by that consumer. Two connectors use distinct slots and publications:

| Connector | Publication | Slot | Kafka topic |
|---|---|---|---|
| `orders-raw` | `raw_orders_publication` | `raw_orders_slot` | `cdc_orders.public.orders` |
| `orders-outbox` | `integration_outbox_publication` | `integration_outbox_slot` | `orders.integration` |

Run `make slots` to observe `slot_name`, `active` and `restart_lsn`; stopped/lagging connectors can **retain WAL files** and consume disk space. In this lab `snapshot.mode=initial` handles startup snapshots; source WAL streaming continues after the snapshot. Resetting volumes destroys connector offsets and slots: intended only for exercises.

## Code map


| Directory / file | Purpose |
|---|---|
| `app/order/domain/`, `app/order/application/`, `app/order/ports/` | Event contract, Order use cases and storage port |
| `app/order/adapters/outbound/postgres_store.py` | Atomic Order + Outbox INSERT; no publishing call |
| `db/001_schema.sql` | Current-state tables and publications |
| `connector/orders-raw.json` | Raw CDC connector settings |
| `connector/outbox-postgres.json` | Outbox Event Router SMT and separate slot |
| `app/bridge/domain/routing.py` | Event-type to RabbitMQ routing-key mapping |
| `app/bridge/adapters/rabbitmq_transport.py` | AMQP exchange, queue, DLQ and publisher confirms |
| `app/bridge/main.py` | Kafka offset committed after RabbitMQ confirmation |
| `app/audit/inbox.py`, `app/audit/main.py` | Persistent Inbox, ACK and DLQ handling |
| `tests/` | Offline contract/unit tests (`make test`) |

## Reliability and deliberate simplifications

This lab demonstrates at-least-once forwarding, not a distributed transaction or end-to-end exactly-once delivery. Publisher confirms protect the bridge's offset-commit boundary; the unique Audit Inbox key protects against duplicate local inserts. The Kafka broker, Connect worker and RabbitMQ are single instances, with local development credentials and limited failure handling. Monitor replication-slot WAL retention, connector recovery, schema evolution and delivery failures in a production design.

### References

- [Apache Kafka in Docker](https://github.com/apache/kafka/tree/trunk/docker)
- [Debezium PostgreSQL connector](https://debezium.io/documentation/reference/3.3/connectors/postgresql.html)
- [Debezium Outbox Event Router SMT](https://debezium.io/documentation/reference/3.3/transformations/outbox-event-router.html)

## Application package layout

`app/order/` contains the Order API and its domain, application, ports and adapters; `app/bridge/` contains the Kafka-to-RabbitMQ bridge; `app/audit/` contains the downstream Audit consumer. Their Docker services and data stores remain independent.
