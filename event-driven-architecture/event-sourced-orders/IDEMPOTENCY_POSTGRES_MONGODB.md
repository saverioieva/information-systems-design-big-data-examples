# Idempotent processing in an Event-Sourced system: PostgreSQL vs MongoDB

This is an **optional storage-level comparison** following the main [Event-Sourced Orders exercise](README.md#5-idempotency-on-the-same-order-service), which now supports idempotent commands on both real Order Service instances. Run the main exercise first. This supplementary example isolates the textbook difference between a separate SQL Inbox table and a bounded MongoDB document with embedded message IDs. It uses its own `demo_*` tables/collection, not the authoritative Order Service streams. Its tiny event model (`OrderCreated`, `OrderApproved`) is intentionally different from the main aggregate.

The demo uses the same **domain** message contract (`app/domain/idempotency.py`) and **application** handler (`app/application/idempotency_service.py`) with one **port** (`app/ports/message_inbox.py`). Only the outbound adapter changes.

## Why it is needed

An event broker or relay can deliver a command/event twice. The consumer must atomically persist **both** (a) that the message ID was processed, and (b) the append to the business event stream. A separate nontransactional `check-if-processed` followed by `append-event` is unsafe under crashes and races.

```mermaid
sequenceDiagram
  participant Broker
  participant Handler
  participant Store
  Broker->>Handler: OrderCreated(messageId = m1)
  Handler->>Store: Atomic marker + event append
  Store-->>Handler: Stored
  Handler-->>Broker: ACK lost (simulated)
  Broker->>Handler: Redeliver m1
  Handler->>Store: Check and insert atomically
  Store-->>Handler: Duplicate, no second event
  Handler-->>Broker: ACK
```

## PostgreSQL: two tables, one local transaction

[`app/adapters/outbound/postgres_inbox.py`](app/adapters/outbound/postgres_inbox.py) inserts into `demo_processed_messages` with a **unique primary key**, then appends to `demo_order_events` **inside the same PostgreSQL transaction**. A per-order advisory transaction lock serializes sequence assignment. Any exception rolls back both writes.

```sql
BEGIN;
INSERT INTO demo_processed_messages (message_id, order_id)
VALUES (:message_id, :order_id)
ON CONFLICT DO NOTHING RETURNING message_id;
-- If a row was inserted, append one event with the next order version.
-- Otherwise skip the business effect.
COMMIT;
```

The demo returns **2 events for 4 deliveries**. `processed_messages` is a persistent Inbox; it is **not** the event stream itself.

## MongoDB: one document, one atomic update

[`app/adapters/outbound/mongo_inbox.py`](app/adapters/outbound/mongo_inbox.py) stores one bounded classroom `demo_order_streams` document per order:

```json
{
  "_id": "Order-123",
  "events": [{"eventType": "OrderCreated", "messageId": "m1"}],
  "processedMessageIds": ["m1"]
}
```

An atomic conditional update checks `processedMessageIds != m1` and **in the same single-document write** adds both the event and the marker (`$push` + `$addToSet`). A redelivery matches no document and makes no change.

**Important trade-off:** an embedded array grows and MongoDB documents have a finite size. For unbounded high-volume event streams use individual event documents, then **multi-document transactions on a replica set** (or a different architecture) to coordinate a separate Inbox with the event append. This example does not claim that separate collections are updated atomically without a transaction.

## Run the comparison

```bash
make up                 # starts both databases and their browser interfaces
make idempotency-all    # runs the comparison against both databases
# Or run make idempotency-postgres / make idempotency-mongo separately.
```

For each backend, the output proves:

| Delivery | Message ID | Expected event count | Result |
|---|---|---|---|
| First `OrderCreated` | `m1` | 1 | appended |
| Duplicate `OrderCreated` | `m1` | 1 | ignored |
| New `OrderApproved` | `m2` | 2 | appended |
| Duplicate `OrderApproved` | `m2` | 2 | ignored |

The IDs are generated anew for each run. The output still displays the event list and reconstructed `APPROVED` state.

## Inspect the stored data

### MongoDB in Mongo Express

1. Open <http://localhost:8186>. Mongo Express starts with `make up` or `make idempotency-mongo`; no additional Compose command is required.
2. Run `make idempotency-mongo` if you have not run the MongoDB demo yet. Refresh the browser: MongoDB creates the database and collection on the first write.
3. Open the `orders_es_demo` database, then the `demo_order_streams` collection.
4. Select the document whose `processedMessageIds` contains the IDs printed by the latest MongoDB run. Each run generates a new `class-...` order ID and new message IDs.
5. Expand or inspect the two arrays in the document (do not edit the data).

Example document (IDs abbreviated for readability; the actual message IDs are UUIDs):

```json
{
  "_id": "class-1234567890",
  "events": [
    {"eventType": "OrderCreated", "messageId": "m1"},
    {"eventType": "OrderApproved", "messageId": "m2"}
  ],
  "processedMessageIds": ["m1", "m2"]
}
```

Compare this document with the console output: the four deliveries resulted in two stored events and two processed message IDs. The replayed state is `APPROVED`. The document does not persist the replayed state or a separate version field; the demo computes the state from the ordered events and derives their versions from their positions in the array.

**Why this matters:** the conditional `$push` and `$addToSet` operations update the same document atomically. The duplicate delivery does not append another event. Mongo Express is only a visualization tool; the atomicity guarantee comes from MongoDB, not the GUI.

Alternatively, inspect the collection using the MongoDB shell:

```bash
docker compose exec mongo mongosh
```

```javascript
use orders_es_demo
show collections
db.demo_order_streams.find().pretty()
// Replace the placeholder with a message ID printed by the demo:
db.demo_order_streams.findOne({processedMessageIds: "<message-id>"})
```

### PostgreSQL in Adminer

Open <http://localhost:8182>, select PostgreSQL and connect with server `db`, database `orders_es`, username/password `eventsourcing`. If necessary run `make up` and `make idempotency-postgres` first. In **SQL command**, execute:

```sql
SELECT * FROM demo_processed_messages;
SELECT * FROM demo_order_events ORDER BY order_id, version;
```

Match the message IDs printed by the PostgreSQL run to the rows in these two tables. For a single order there are two markers and two event rows. The PostgreSQL and MongoDB runs generate independent identifiers; compare the number and meaning of the stored events, not equality of the IDs.

### Cleanup

Use `make down` to stop the stack, including both GUIs. The named database volumes survive this command. Use `make reset` only when you want to delete both databases' stored demo data.

Mongo Express has authentication disabled and is exposed only on `127.0.0.1:8186`. It is intended for local teaching, not production or public access.

**This is not an exactly-once message-delivery guarantee.** It is idempotent local processing under at-least-once delivery, with a documented storage atomicity boundary.

The supplementary storage-level demo entry point is `scripts/demo_idempotency_backend.py`; the production-like domain, application and adapters remain under `app/`.
