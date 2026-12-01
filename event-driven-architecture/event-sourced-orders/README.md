# Example 02 — Event-Sourced Orders (PostgreSQL and MongoDB)

This lab implements **one Order Service, one domain model and two interchangeable Event Store adapters**. Run the same REST operations against PostgreSQL and MongoDB and observe how the same business events are persisted, replayed and protected against concurrent writes. Both databases are authoritative Event Stores for their own service instance; neither replicates the other.

This is the second persistence laboratory in [Chapter 5 — Event-Driven Architecture](../README.md). First run [Aggregate-Only](../aggregate-only/) to see current-state persistence; then compare it with append-only event streams here.

## 1. Architecture and learning objectives

```mermaid
flowchart TD
  Client[Swagger UI / HTTP client] --> API[FastAPI HTTP adapter]
  API --> Service[OrderService]
  Service --> Port[OrderStore port]
  Port --> PG[EventsourcingOrderStore]
  Port --> MG[MongoOrderStore]
  PG --> Framework[eventsourcing Application / repository]
  Framework --> PGDB[(PostgreSQL)]
  MG --> MGDB[(MongoDB)]
  Framework --> Domain[Order aggregate and domain events]
  MG --> Domain
```

- **Same business rules and HTTP contract**: create, add items, approve, cancel, read current or historical state.
- **Event Sourcing**: events, not current-state rows, are the source of truth.
- **Snapshots**: every two events, save a derived representation of the aggregate.
- **Optimistic locking**: compare the expected version and protect the final append against concurrent writers.
- **Idempotency**: optionally supply a message ID to the add-item operation; duplicate delivery does not repeat the business effect.
- **Ports & Adapters**: change infrastructure without changing the domain, application service or inbound API.

The two containers are built from the **same Dockerfile and application code**. `app/main.py` selects the adapter through `ORDER_STORE_BACKEND` (`postgres` or `mongo`). PostgreSQL uses the real [`eventsourcing`](https://eventsourcing.readthedocs.io/) persistence module; MongoDB uses a small custom adapter that reuses the library's `Order`, events, mapper and snapshots. The domain depends on the library's `Aggregate` and `@event` decorator: this is an intentional teaching compromise, not a fully framework-independent domain.

## 2. Start the lab and open the GUIs

Requirements: Docker with Compose v2 (including `--wait`), Make, Python 3 for the optional client scripts.

```bash
make up
docker compose ps
```

Both service instances, both databases and both database GUIs start automatically. No separate GUI startup command is needed. The test and optional demo containers have Compose profiles and do not start during a normal `docker compose up -d`.

| Interface | URL | Purpose |
|---|---|---|
| Order Service (PostgreSQL) | <http://localhost:8102/docs> | Execute REST operations backed by PostgreSQL |
| Order Service (MongoDB) | <http://localhost:8103/docs> | Execute the same operations backed by MongoDB |
| Adminer | <http://localhost:8182> | Inspect PostgreSQL event and snapshot rows |
| Mongo Express | <http://localhost:8186> | Inspect MongoDB event stream documents |

**Adminer login:** System `PostgreSQL`, Server `db`, Username `eventsourcing`, Password `eventsourcing`, Database `orders_es`. Select **SQL command** to run the queries below, or select a table and then **Select data** to browse rows.

**Mongo Express:** open the `orders_es` database and `order_streams` collection. They appear after the first order is created in the MongoDB-backed API. Refresh the browser after each command and open the document identified by the order UUID. Do not edit the database documents or event rows manually during the lab.

Both database GUIs are bound to localhost. Mongo Express and MongoDB have no authentication in this local teaching stack; do not expose them publicly. The PostgreSQL host port is `55432`.

## 3. Guided exercise: create, append, replay and approve

Follow the steps first in the PostgreSQL Swagger UI, then repeat them in the MongoDB Swagger UI. In Swagger, expand the operation, select **Try it out**, fill in the body and path parameters, and click **Execute**. Examine the HTTP status code and response body. Each service generates its own order UUID: copy the `id` returned by that service and reuse it in the subsequent operations on that service only.

### Step 1 — Create an order (version 1)

`POST /orders`

```json
{
  "consumer_id": "c-1",
  "restaurant_id": "r-1",
  "line_items": [
    {"menu_item_id": "pizza", "name": "Pizza", "price": 8, "quantity": 1}
  ]
}
```

Expected: HTTP `201`, `state = APPROVAL_PENDING`, `row_version = 1`, `state_version = 1`, `order_total = "8.0"` (decimal formatting may vary). Copy the `id` field.

- **PostgreSQL:** a row with event topic ending in `Order.Created` is inserted into `orderapplication_events`.
- **MongoDB:** a new document in `orders_es.order_streams` has `_id` equal to the returned UUID, `version: 1`, one entry in `events`, empty `snapshots` and `processedMessageIds` arrays.

The event contains the original creation data, not a mutable order row.

### Step 2 — Add an item (version 2) and inspect a snapshot

`POST /orders/{order_id}/items` (replace the path parameter with the UUID)

```json
{
  "menu_item_id": "water",
  "name": "Water",
  "price": 2,
  "quantity": 1,
  "expected_version": 1
}
```

Expected: HTTP `200`, `row_version = 2`, two line items, total 10. An `ItemAdded` event is appended. The original creation event remains unchanged. A snapshot at version 2 is created automatically.

In Adminer, open the events and snapshots tables. In Mongo Express, expand the `events` and `snapshots` arrays of the same stream document. A snapshot contains a serialized aggregate state, not just the command payload.

### Step 3 — Replay a historical version

`GET /orders/{order_id}/versions/{version}` with `version = 1`.

Expected: HTTP `200`, only Pizza, total 8, version 1. Now invoke `GET /orders/{order_id}`: Water is present and the current version is 2. The historical read did not modify the stored stream. Try requesting version 3 before it exists: HTTP `404`.

A read at version 1 cannot use a snapshot at version 2. A read at version 2 can use it directly. Later versions replay only events after the latest eligible snapshot.

### Step 4 — Try a stale command (optimistic locking)

`POST /orders/{order_id}/approve`

```json
{"expected_version": 1}
```

Expected: HTTP `409 Conflict` because the current stream version is 2. No event or snapshot is appended. An application-level expected-version check is useful, but it does not by itself protect two writers that both loaded version 2: the persistence adapter also guards the append (see Section 6).

### Step 5 — Approve with the correct version

Repeat the same operation with:

```json
{"expected_version": 2}
```

Expected: HTTP `200`, `APPROVED`, version 3. The new event is `OrderApproved`. A current read uses snapshot v2 and applies event v3. A historical read at v2 still returns `APPROVAL_PENDING`.

Optional: call `POST /orders/{order_id}/cancel` with `expected_version: 3`; a cancellation event and snapshot v4 are created. Trying to add an item to an approved or cancelled order returns HTTP `400` (business rule violation).

| Step | Event appended | Current version | Snapshot |
|---|---|---:|---|
| Create | `Created` | 1 | — |
| Add item | `ItemAdded` | 2 | v2 |
| Historical read | — | 2 | unchanged |
| Stale approval | — | 2 | unchanged |
| Correct approval | `OrderApproved` | 3 | v2 |
| Optional cancellation | `OrderCancelled` | 4 | v4 |

### Automated equivalent

```bash
make demo             # same sequence on both service instances
# Or separately:
make demo-postgres
make demo-mongo
```

The script prints the UUID and the responses. Each run creates a new order. The scripted sequence ends at version 3; cancellation is optional in the manual exercise.

## 4. Inspect the physical data

### PostgreSQL — one row per stored event

In Adminer → SQL command, substitute the UUID of an order created on port 8102:

```sql
SELECT originator_version, topic, convert_from(state, 'UTF8') AS payload
FROM orderapplication_events
WHERE originator_id = 'REPLACE-WITH-POSTGRES-ORDER-UUID'::uuid
ORDER BY originator_version;
```

```sql
SELECT originator_version, topic, convert_from(state, 'UTF8') AS snapshot
FROM orderapplication_snapshots
WHERE originator_id = 'REPLACE-WITH-POSTGRES-ORDER-UUID'::uuid
ORDER BY originator_version;
```

`topic` identifies the Python event class; `state` is the library's serialized JSON payload stored as bytes. The event identity is the pair `(originator_id, originator_version)`. `order_head` is an additional derived SQL projection with the current version and schema information; it is **not** the event store. Its update is a separate transaction and is not guaranteed atomic with event appends.

**Why `originator_id` instead of `aggregate_id`?** `eventsourcing` calls the object that emits a domain event its *originator*. Here that object is the Order aggregate, so `originator_id` is the order UUID (the aggregate ID), and `originator_version` is its version at the event. `topic` identifies the event class and `state` contains the serialized event data. These are framework naming conventions, not additional domain concepts. In the later [Saga and CQRS labs](../README.md#event-sourcing-framework-based-vs-explicit-implementation), the corresponding columns are `aggregate_id`, `version`, `event_type` and `payload`. A message ID is a separate identifier used for deduplication.

### MongoDB — one bounded document per event stream

In Mongo Express, select `orders_es` → `order_streams`. Open the document whose `_id` equals the UUID returned by port 8103. Inspect `version`, `events`, `snapshots` and `processedMessageIds`. The event topic and serialized state carry the same domain information as the PostgreSQL rows.

Illustrative abbreviated document after Step 5 (real payloads contain more fields):

```json
{
  "_id": "<mongo-order-uuid>",
  "version": 3,
  "events": [
    {"version": 1, "topic": "app.domain.models:Order.Created", "state": {"consumer_id": "c-1"}},
    {"version": 2, "topic": "app.domain.models:Order.ItemAdded", "state": {"menu_item_id": "water"}},
    {"version": 3, "topic": "app.domain.models:Order.OrderApproved", "state": {}}
  ],
  "snapshots": [{"version": 2, "topic": "eventsourcing.domain:Snapshot", "state": {}}],
  "processedMessageIds": []
}
```

The UUID and transcoded values may be represented differently from the API JSON. `version` at the document root is an atomic stream-head counter; the events themselves remain the authoritative business history. No separate `order_head` collection is required.

For shell inspection:

```bash
make inspect             # PostgreSQL event rows and decoded payloads
make inspect-snapshots   # PostgreSQL snapshot versions
make inspect-mongo       # MongoDB documents
```

Or use a targeted MongoDB query:

```bash
docker compose exec mongo mongosh orders_es
```

```javascript
db.order_streams.findOne({_id: "REPLACE-WITH-MONGO-ORDER-UUID"})
```

## 5. Idempotency on the same Order Service

An expected-version check prevents conflicting writes; it does not identify a redelivered message. This exercise simulates delivery through HTTP, without a real message broker. It uses the actual Order aggregate and Event Store, not a separate demo service.

Create a **fresh order** using Step 1, then call `POST /orders/{order_id}/items` with:

```json
{
  "menu_item_id": "water",
  "name": "Water",
  "price": 2,
  "quantity": 1,
  "expected_version": 1,
  "message_id": "m1"
}
```

Submit the **identical request a second time** (keep `expected_version: 1` and `message_id: m1`). Both responses are HTTP `200`, version 2, Water quantity 1. The accepted message is recognized before the version check, so a retry does not become a stale-command error. The API returns the current aggregate state, not a cached original HTTP response.

Next send the same item with `message_id: m2` and `expected_version: 2`, then repeat that request. Expected results:

| Delivery | Stream version | Water quantity |
|---|---:|---:|
| m1 first | 2 | 1 |
| m1 repeated | 2 | 1 |
| m2 first | 3 | 2 |
| m2 repeated | 3 | 2 |

Reusing `m1` with a different item payload returns `400`. A new message with a stale expected version returns `409`. Message IDs are scoped to one order and this add-item command; the lab does not claim global deduplication for every operation.

In PostgreSQL, inspect the event payloads in `orderapplication_events`. There are exactly two `ItemAddedFromMessage` events (one per accepted ID) plus `Created`. The ID and business effect are part of the **same stored event**, and replay restores the processed-ID state, including in snapshots. A unique stream-version constraint arbitrates concurrent appends. In MongoDB, inspect the same event types in `order_streams.events` and the `processedMessageIds` array: the event append, marker, new version and optional snapshot are part of one conditional document update.

```bash
make demo-idempotency
```

This command runs the four-delivery scenario on both services using fresh orders. For the specific textbook comparison between a separate SQL Inbox table and an embedded MongoDB marker, see [PostgreSQL vs MongoDB Idempotency](IDEMPOTENCY_POSTGRES_MONGODB.md). That optional exercise uses separate demo tables/collection; the main exercise above uses the real API and real aggregate.

## 6. How the adapters implement the same contract

| Concern | PostgreSQL | MongoDB |
|---|---|---|
| Authoritative storage | `orderapplication_events` | `order_streams.events` |
| Event serialization | `eventsourcing` mapper and transcoder | Same mapper/transcoder, JSON embedded in BSON |
| Append guard | Unique `(originator_id, originator_version)` | Compare-and-set on `_id` and `version` |
| Snapshots | Separate `orderapplication_snapshots` table | Embedded `snapshots` array |
| Idempotency (API exercise) | Message ID stored with business event; restored by replay | Message ID in event and embedded marker, one atomic update |
| Read current/history | Library repository | Latest eligible snapshot + subsequent domain events |
| Extra projection | `order_head` (separate transaction) | Stream-head version in document |

The critical MongoDB write in [`mongo_order_store.py`](app/adapters/outbound/mongo_order_store.py) has the following shape:

```python
collection.update_one(
    {"_id": str(order.id), "version": base_version},
    {"$set": {"version": order.version}, "$push": {"events": {"$each": events}}},
)
```

The real code includes snapshot and processed-ID updates when needed. If another writer has advanced the version, no document matches and the API returns `409` (unless the same message was already accepted). This is a storage-level check, not an in-memory lock. PostgreSQL rejects duplicate event versions through its unique constraint. Both adapters check the state read from the Event Store before applying a command.

**MongoDB trade-off:** this deliberately bounded aggregate document avoids multi-document transactions. The BSON document limit is 16 MiB, and the adapter reads the entire stream document even when replay begins from a snapshot. It illustrates the mechanism but is not suitable for unbounded streams. A production design might store individual event documents and coordinate stream heads and Inbox records using transactions on a replica set. Neither adapter in this lab implements reliable broker publishing, notification-log equivalence or global exactly-once delivery.

**Why the later labs use a custom Event Store:** this example concentrates on the aggregate lifecycle, snapshots and interchangeable persistence adapters. The later Saga labs implement the Event Store explicitly with `psycopg` to expose how event appends, Inbox deduplication and Outbox intents share a local transaction. They do not use the `eventsourcing` library or its snapshot infrastructure. Both approaches implement Event Sourcing; neither requires the other. The MongoDB Event Store here is authoritative, unlike the derived MongoDB projection in the CQRS lab.

## 7. Connect the code to the lecture slides

| Slide concept | Code to follow |
|---|---|
| Aggregate-only vs Event Sourcing | Compare `../aggregate-only` with this lab's `OrderStore` adapters |
| Command methods / `process()` | [`order_service.py`](app/application/order_service.py), then the adapter and the `Order` method |
| Applying events / `apply()` | [`models.py`](app/domain/models.py): decorated methods; the framework's `mutate()` applies stored events during replay |
| Event Store | [`eventsourcing_application.py`](app/adapters/outbound/eventsourcing_application.py) and [`eventsourcing_store.py`](app/adapters/outbound/eventsourcing_store.py) vs [`mongo_order_store.py`](app/adapters/outbound/mongo_order_store.py) |
| Optimistic locking | PostgreSQL unique event version vs MongoDB conditional update |
| Snapshots | `snapshotting_intervals = {Order: 2}` vs `Snapshot.take(order)` |
| Idempotent message processing | `ItemAddedFromMessage`, `has_item_message()` and the retry logic in both adapters |
| Event schema evolution | [`upcasting.py`](app/infrastructure/upcasting.py): standalone version-1-to-version-2 payload example; **not** registered in live deserialization |
| Hexagonal Architecture | [`main.py`](app/main.py), [`order_store.py`](app/ports/order_store.py), [`http_api.py`](app/adapters/inbound/http_api.py) |

The `eventsourcing` decorator combines event creation and application; there is no handwritten `process()`/`apply()` switch here. The Saga labs show explicit implementations of those methods. The mapper preserves UUIDs, timestamps, custom `OrderLineItem` snapshot values and event type names. Do not confuse `row_version` / `state_version` (aggregate stream position) with `aggregate_schema_version` / `event_schema_version` (schema evolution).

## 8. Test, restart and clean up

```bash
make test                       # offline tests, in-memory and fake collection
make test-integration            # both real database suites
# Or: make test-integration-postgres / make test-integration-mongo
make logs
make down
```

The integration suites run the same HTTP contract against each database. Additional tests inspect event and snapshot persistence and verify conflicting writes, including concurrent MongoDB appends and concurrent duplicate deliveries. The fake-collection tests demonstrate adapter logic only, not actual MongoDB concurrency guarantees.

`make down` stops both APIs and GUIs but preserves named volumes. Run `make up` again and retrieve an existing order UUID from the corresponding Swagger UI to confirm persistence. `make reset` **deletes both database volumes and all lab data**. No reset is required merely to switch between APIs; they are independent instances. Existing PostgreSQL events retain their original event classes. Existing MongoDB data from the earlier optional Inbox example remains in `orders_es_demo`; it is not automatically migrated into the new authoritative `orders_es` store.
