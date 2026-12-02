# GraphQL Gateway + Event-Sourced Saga + CQRS

This capstone applies Chapter 6's External API Patterns to the complete Chapter 5 [event-sourced CQRS backend](../../event-driven-architecture/event-sourced-cqrs-query-service/). Unlike the introductory [GraphQL lab](../graphql-gateway/), writes are durable and trigger real asynchronous workflows. The same GraphQL contract is implemented twice: **Strawberry (code-first)** and **Ariadne (schema-first)**. Both use the same HTTP proxy module; no domain logic, service source or database is duplicated by the gateways.

## Architecture and learning objectives

```mermaid
flowchart TD
  C[GraphQL client] --> S[Strawberry gateway]
  C --> A[Ariadne gateway]
  S --> P[HTTP proxy]
  A --> P
  P -->|mutation / selected fields| O[Order Service]
  P -->|payment field| Acc[Accounting Service]
  P -->|kitchen field| K[Kitchen Service]
  P -->|delivery field / mutations| D[Delivery Service]
  P -->|saga field| SO[Saga Orchestrator]
  P -->|orderView| H[Order History Service]
  O --> PG[(Order Event Store)]
  Acc --> AP[(Accounting Event Store)]
  K --> KP[(Kitchen Event Store)]
  D --> DP[(Delivery Event Store)]
  SO --> SP[(Saga Event Store)]
  O <-->|Saga messages| R[RabbitMQ]
  Acc <-->|Saga messages| R
  K <-->|Saga messages| R
  SO <-->|Saga messages| R
  R <-->|Saga messages| D
  D -->|Integration Events| R
  R --> B[Messaging Bridge]
  B --> KF[Kafka]
  KF --> H
  H --> M[(MongoDB read model)]
```

- **GraphQL** defines the external API, not the transaction model. A mutation calls a backend command; it does not coordinate the Saga itself.
- **Event Sourcing + Saga**: Order, Accounting, Kitchen and Saga Orchestrator use separate PostgreSQL Event Stores. Delivery owns a fifth. Its creation is the final retriable step of the create-order Saga; starting and completing a delivery are independent local commands.
- **API Composition**: `order` calls Order; each selected `payment`, `kitchen`, `delivery` or `saga` field triggers a separate REST call. Unselected fields do not trigger those calls. Fields are nullable: a participant may not exist yet, or a downstream error may produce partial data.
- **CQRS**: `orderView` calls the History Service once and reads the local MongoDB projection and its metadata. The projection is asynchronous and contains current denormalized state, not a timeline.
- **Messaging**: the existing RabbitMQ-based backend uses its Transactional Outboxes; the Messaging Bridge selectively forwards `integration.#` messages to Kafka for read-side retention/replay. No Debezium or subscriptions are introduced here.

**Event Store implementation:** the reused Chapter 5 backend uses Python `eventsourcing` for authoritative PostgreSQL events, replay and snapshots. Its custom recorder hook preserves local atomic Inbox/Outbox writes. MongoDB remains a derived CQRS store: the `order_history` materialized business view is separate from periodic `aggregate_snapshots`, `projection_metadata` and `projection_checkpoints`. A single-node replica set provides local transactions across the live collections. The gateways access only HTTP APIs; neither gateway reads databases directly. See the [Chapter 5 implementation notes](../../event-driven-architecture/README.md#event-sourcing-with-reliable-messaging).

## 1. Start the entire stack

Requirements: Docker Engine/Desktop, Docker Compose **v2.20.3+** (for `include`), GNU Make, enough memory for the Chapter 5 stack plus two gateways, and the full repository directory layout.

If the standalone Chapter 5 CQRS lab is running, stop it first **from its own directory** (`make down`). The capstone includes its Compose configuration but starts a separate Compose project with its own volumes; it reuses source code, not the already-running containers or their data. Host ports overlap. The original introductory GraphQL lab has different ports, but stopping it is advisable to save memory.

From `external-api-patterns/graphql-saga-cqrs/`:

**Upgrade from the previous embedded-document version:** run `make reset` here before `make up`. This deletes all persisted data in this capstone project (PostgreSQL, MongoDB, RabbitMQ, Kafka and demo volumes). No migration is provided. The standalone Chapter 5 project has independent volumes and must be reset separately if used.

```bash
make up
make ps
```

Compose `include` resolves the Chapter 5 build paths relative to its own Compose file. Both gateways and all backend services share the same project network; `app/shared/proxy.py` uses DNS service names (`order`, `accounting`, `kitchen`, `delivery`, `history`, `orchestrator`). Do not copy backend directories into this lab.

| GUI | URL | Purpose |
|---|---|---|
| Strawberry GraphiQL | <http://localhost:9206/graphql> | Code-first schema and resolvers |
| Ariadne GraphQL IDE | <http://localhost:9306/graphql> | Schema-first SDL and resolvers |
| Order Swagger | <http://localhost:8211/docs> | Authoritative order API |
| Accounting Swagger | <http://localhost:8212/docs> | Payment aggregate |
| Kitchen Swagger | <http://localhost:8213/docs> | Kitchen aggregate |
| Saga Swagger | <http://localhost:8214/docs> | Saga state and events |
| History Swagger | <http://localhost:8215/docs> | Live composition and CQRS queries |
| Delivery Swagger | <http://localhost:8216/docs> | Delivery aggregate and state transitions |
| Adminer | <http://localhost:8184> | PostgreSQL, database `events`, credentials `demo` / `demo` |
| Mongo Express | <http://localhost:8187> | `order_history.order_history` materialized view |
| Kafka UI | <http://localhost:8087> | `orders.integration`, group `order-history-view` |
| RabbitMQ Management | <http://localhost:15683> | `lab` / `lab`; queues and exchange |

## 2. Explore the GraphQL GUI

Open either IDE. The query editor accepts GraphQL operations. Use its Execute/Run button (usually Ctrl+Enter or Cmd+Enter) to submit the current operation; the response panel displays `data` and any `errors`. Open the Docs/Schema explorer to inspect `Query`, `Mutation`, `Order`, `OrderView`, `ServiceState`, `SagaState` and `OrderItemInput`. Use the variables panel for JSON variables, not GraphQL syntax. The exact layout depends on the IDE. If several operations are pasted into the editor, select the one you intend to run, or paste them one at a time.

The new MongoDB collection layout requires the reset described above. Rebuilding images alone does not migrate existing documents.

Both gateways expose `ID!` for order identifiers; use the UUID returned by `createOrder`. Unlike the introductory lab, data is not pre-seeded. All examples below can be executed in both IDEs, and an order created in one can be queried from the other.

## 3. Create an order: mutation and asynchronous Saga

Paste this mutation and execute it:

```graphql
mutation Create {
  createOrder(consumerId: "consumer-101", restaurantId: "restaurant-4", items: [
    {menuItemId: "pizza", name: "Pizza", price: 14.0, quantity: 1},
    {menuItemId: "water", name: "Water", price: 2.0, quantity: 2}
  ]) {
    orderId
    status
    total
    version
  }
}
```

Expected mutation response (UUID varies):

```json
{"data":{"createOrder":{"orderId":"<new UUID>","status":"PENDING","total":18.0,"version":1}}}
```

The mutation resolver calls `POST /orders` once. The Order aggregate appends `OrderCreated` and saves the outgoing notification in its Outbox. The Saga starts asynchronously; the mutation does not wait for account validation, ticket creation, payment authorization, ticket/order approval, delivery creation or the CQRS projection. Successful authorization is the pivot. The Saga is complete only after the delivery-creation reply. Copy the UUID and retain it for the next steps.

## 4. Top-level and nested resolvers: live API Composition

Use this operation, then set the variables panel as shown below:

```graphql
query Minimal($id: ID!) {
  order(orderId: $id) { orderId status version }
}
```

```json
{"id":"<UUID from step 3>"}
```

Only Order is called. Now replace the query with this one, keeping the variables:

```graphql
query Detailed($id: ID!) {
  order(orderId: $id) {
    orderId status total version
    items { menuItemId name price quantity }
    payment { status version }
    kitchen { status version }
    delivery { status version }
    saga { status step pivotPassed version }
  }
}
```

Expected when the Saga has completed (versions are from the simple happy path):

```json
{"data":{"order":{"orderId":"<UUID>","status":"APPROVED","total":18.0,"version":2,"items":[{"menuItemId":"pizza","name":"Pizza","price":14.0,"quantity":1},{"menuItemId":"water","name":"Water","price":2.0,"quantity":2}],"payment":{"status":"AUTHORIZED","version":2},"kitchen":{"status":"APPROVED","version":2},"delivery":{"status":"CREATED","version":1},"saga":{"status":"COMPLETED","step":"DONE","pivotPassed":true,"version":14}}}}
```

Immediately after creation some fields may be `null` because the corresponding aggregates have not yet been created. Re-execute the query until the expected states appear. The Saga completes only after `CreateDelivery` has succeeded. `pivotPassed` becomes true when the orchestrator receives the successful authorization reply; the remaining steps are retriable. The subsequent start and completion of Delivery are independent of the Saga. This is not a distributed snapshot: the resolver responses may represent different instants.

Observe service calls in a second terminal:

```bash
docker compose logs -f --tail=0 order accounting kitchen delivery orchestrator history
```

Execute the minimal query, then the detailed query. The minimal query should produce one Order API call; the detailed query adds one call each to Accounting, Kitchen, Delivery and Orchestrator. `items` is already part of the Order response and does not need another call. GraphQL sibling field resolvers can execute asynchronously; one GraphQL HTTP request does not imply one backend request.

## 5. Query the same order through CQRS

Keep the same ID in the variables panel:

```graphql
query Projection($id: ID!) {
  orderView(orderId: $id) {
    orderId total orderStatus paymentStatus kitchenStatus deliveryStatus
    sourceVersions { source version }
    updatedAt
  }
}
```

After catch-up, expect `APPROVED`, `AUTHORIZED`, `APPROVED`, `CREATED`, `total: 18.0`, and source versions order=2, accounting=2, kitchen=2, delivery=1. Before the projection arrives, `orderView` can be `null` or incomplete. Refresh the query; GraphQL does not make CQRS synchronous.

The `orderView` resolver calls `GET /find-order/{id}/cqrs` in History only; the History Service reads MongoDB, not the other source APIs. Contrast this with `order` with nested fields. The same business information can be obtained via different backend read strategies.

Open [Mongo Express](http://localhost:8187), select database `order_history`, collection `order_history` and open the document with the UUID as `_id`. Compare the current business fields with GraphQL. In `projection_metadata` find the same `_id` to inspect `source_versions`, `processed_message_ids`, and pending observations. In `aggregate_snapshots` inspect the local periodic snapshots under `sources`. `projection_checkpoints` holds the offline checkpoint generation and Kafka offsets. Use Adminer to inspect the authoritative streams, not to join databases. In Kafka UI, inspect the integration records keyed by that UUID and the `order-history-view` offsets. The orchestrator's private Domain Events are not copied into the read model; only its public terminal outcome marker is retained in `projection_metadata.saga_outcome`.

You can compare the two REST strategies as well with History Swagger or `make demo-comparison` (creates another order).

## 6. Advance the Delivery lifecycle using GraphQL mutations

The order must already have `delivery.status: CREATED` (step 4). Run each operation separately, using the same JSON variables:

```graphql
mutation Start($id: ID!) {
  startDelivery(orderId: $id) { status version }
}
```

Expected: `STARTED`, version 2. Then run:

```graphql
mutation Complete($id: ID!) {
  completeDelivery(orderId: $id) { status version }
}
```

Expected: `COMPLETED`, version 3. If you attempt completion before start, the mutation returns a GraphQL error (downstream HTTP 409); no event is appended. Retrying an already completed transition does not append another event.

Re-run the detailed and projection queries. The order remains `APPROVED`, the Saga remains `COMPLETED`, and delivery eventually becomes `COMPLETED` in both read strategies. Use Delivery Swagger `GET /events/{order_id}` or Adminer server `delivery-db` to inspect `DeliveryCreated`, `DeliveryStarted`, `DeliveryCompleted`. Observe the three integration records in Kafka and `source_versions.delivery: 3` in MongoDB collection `projection_metadata`.

The mutation changes the authoritative Delivery Aggregate; MongoDB changes later via the event pipeline, never by direct GraphQL writes.

## 7. Aliases and two orders in one query

Create a second order by repeating step 3. Copy its UUID. Aliases allow two calls to the same field in one GraphQL operation:

```graphql
query TwoOrders($first: ID!, $second: ID!) {
  firstOrder: order(orderId: $first) { orderId status delivery { status } }
  secondOrder: order(orderId: $second) { orderId status payment { status } }
}
```

```json
{"first":"<first UUID>","second":"<second UUID>"}
```

Each alias invokes the root resolver for a different order; only the selected nested fields call their respective services. This illustrates how nested and repeated fields can multiply backend requests. There is no DataLoader/batching in this teaching implementation.

## 8. Compensation and partial failure

### Business rejection: Saga compensation

Run the `createOrder` mutation from step 3 with `rejectPayment: true` (add it after `restaurantId`, before `items`). It creates a new UUID and returns `PENDING`. Repeat the detailed query for that UUID until the Saga is `COMPENSATED`, `pivotPassed: false`. Accounting records `AccountValidated` and `AccountAuthorizationFailed`, Kitchen records `TicketCreated` and `TicketRejected`, Order records `OrderCreated` and `OrderCancelled`. Payment was declined at the pivot, so there is no successful authorization to void. Delivery is `null` in the live query, `deliveryStatus: NOT_STARTED` in the projection.

Also try `rejectAccount: true` and `rejectKitchen: true` on separate new orders. These simulate a failed validation or ticket creation before authorization. All three are business rejections; a mutation itself is not a distributed transaction. GraphQL returns the initial Order, not a synchronous Saga result.

### Post-pivot forward recovery

Stop only Delivery in this Compose project:

```bash
docker compose stop delivery
```

Run a normal `createOrder` mutation, copy its UUID, and execute this query (omit the live `delivery` field because that service is offline):

```graphql
query WaitingForDelivery($id: ID!) {
  order(orderId: $id) {
    status
    payment { status }
    kitchen { status }
    saga { status step pivotPassed }
  }
  orderView(orderId: $id) { orderStatus deliveryStatus }
}
```

After the successful authorization and approvals, expect Order `APPROVED`, payment `AUTHORIZED`, Kitchen `APPROVED`, and Saga `RUNNING / CREATING_DELIVERY / true`. The projection may lag and may show `NOT_STARTED` for Delivery. The Saga does not compensate after the pivot. Inspect the durable `es.saga.delivery` queue in RabbitMQ Management. Restore Delivery with `docker compose start delivery`, re-execute the detailed query and wait for `delivery.status: CREATED` and `saga.status: COMPLETED`. Start and complete the delivery with the mutations from step 6; the Saga stream stays unchanged.

### Technical outage: compare live and projected reads

For an already projected successful order, stop Kitchen from the capstone directory:

```bash
docker compose stop kitchen
```

Run the detailed query again. The nullable `kitchen` field becomes `null` and the GraphQL response includes an `errors` entry identifying the unavailable service. Other fields can still be returned. The minimal query does not request Kitchen and can succeed. `orderView` can still return the last projected state. This is a read availability advantage, **not** a guarantee that the view is fresh. No circuit breaker is implemented in this gateway.

Always restore the service after the exercise:

```bash
docker compose start kitchen
```

## 9. Compare code-first and schema-first

| Concern | Strawberry | Ariadne |
|---|---|---|
| Object and input types | `@strawberry.type` and `@strawberry.input` | `app/ariadne_gateway/schema.graphql` SDL |
| Top-level resolvers | Methods in `Query` | `@query.field(...)` |
| Nested resolvers | Decorated `Order` methods | `ObjectType("Order")` and `@order_type.field(...)` |
| Mutation resolvers | `@strawberry.mutation` | `@mutation.field(...)` |
| Proxy classes/functions | Shared `app/shared/proxy.py` HTTP adapter | Same adapter |

Use the schema explorer in both IDEs to compare `ID`, list and nullability definitions. Run the same queries and mutations in both. The SDL and code-first schema intentionally expose the same field types and arguments; the implementation approach differs. Both gateways delegate business rules and storage to Chapter 5. There are no subscriptions, because this lab focuses on queries, aliases, recursive resolver execution and mutations covered in the slides.

## 10. Tests and cleanup

```bash
make test             # both GraphQL contracts, mocked HTTP adapter
make down             # stop this Compose project; preserve its volumes
# make reset           # OPTIONAL: permanently deletes this project's persisted data
```

The complete Chapter 5 walkthrough (Saga, Outbox, Delivery, projection replay) remains in [its README](../../event-driven-architecture/event-sourced-cqrs-query-service/README.md). To run its replay target, use the Chapter 5 lab directly with its own stack and volumes. Do not mix the two projects or assume their data is shared.

Scope: localhost teaching stack, simple pricing and delivery states, no real payments/rider assignment, authentication, rate limiting, production tracing or subscriptions. Integration events are at-least-once and the read view is eventually consistent. Docker runtime behavior should be checked on the actual lab machine.


## Optional consistency tokens from the GraphQL GUI

Open either Strawberry or Ariadne. To demonstrate a guaranteed lag while both gateways remain online, stop only the bridge in this lab's directory (`docker compose stop stream-bridge`). Execute:

```graphql
mutation {
  createOrder(consumerId:"consumer-101", restaurantId:"restaurant-4",
    items:[{menuItemId:"pizza", name:"Pizza", price:14, quantity:1}]) {
    orderId status eventId sagaToken
  }
}
```

Copy `orderId` and `eventId` into the variables panel, then execute:

```graphql
query ViewAfterCommand($id: ID!, $token: ID!) {
  orderView(orderId:$id, eventId:$token) {
    orderId orderStatus paymentStatus kitchenStatus deliveryStatus
  }
}
```

```json
{"id":"<ORDER_ID>", "token":"<EVENT_ID>"}
```

The nullable `orderView` field returns `null` with a GraphQL error whose `extensions.code` is `PROJECTION_NOT_READY`, `httpStatus` is `409` (the upstream REST status), and `retryable` is true. GraphQL execution normally returns an HTTP 200 envelope with an `errors` array. Run `docker compose start stream-bridge`, then execute the identical query until it succeeds. This checks only the requested event, not Saga completion. Use `orderView` without `eventId` for ordinary eventually consistent reads. `startDelivery` and `completeDelivery` also expose `eventId`; repeat the same experiment with a delivery transition if desired. See the backend README for the local snapshot and checkpoint rebuild demonstrations. The capstone exposes the same backend; neither gateway reads the MongoDB collections directly.

### Read after the entire Saga

Both tokens are returned by `createOrder`, so no extra request to the orchestrator is needed:

```graphql
mutation {
  createOrder(consumerId:"consumer-101", restaurantId:"restaurant-4",
    items:[{menuItemId:"pizza", name:"Pizza", price:14, quantity:1}]) {
    orderId status eventId sagaToken
  }
}
```

The initial `eventId` and `sagaToken` have exactly the same value: the ID of `OrderCreated`, also used as the Saga correlation ID. This is a convention of the Create Order Saga, not a requirement for all Sagas. The token stays stable, while later commands have different Event IDs. Copy `orderId` and `sagaToken` from the **mutation response** into the variables panel:

```graphql
query ViewAfterSaga($id: ID!, $token: ID!) {
  orderView(orderId: $id, sagaToken: $token) {
    orderId orderStatus paymentStatus kitchenStatus deliveryStatus
  }
}
```

```json
{"id":"<ORDER_ID>", "token":"<SAGA_TOKEN>"}
```

Both Strawberry (code-first) and Ariadne (schema-first) expose the same nullable arguments: `eventId: ID = null` and `sagaToken: ID = null`. Omit both for ordinary eventually consistent reads, use `eventId` for a single event, use `sagaToken` for the whole terminal Saga, or supply both for both guarantees. A terminal Saga may have succeeded (`COMPLETED`) or compensated (`COMPENSATED`); its effects must all be incorporated. The orchestrator publishes a terminal Integration Event carrying the required IDs; the Query Event Handler stores it in MongoDB metadata and checks the IDs locally. Clients do not supply lists of events and neither gateway calls the orchestrator for `orderView`.

If the terminal marker has not arrived or some required events have not been incorporated, `orderView` is null with `extensions.code: PROJECTION_NOT_READY`, `retryable: true`, `httpStatus: 409`, `sagaToken`, `sagaOutcomePending` and `missingEventIds`. GraphQL normally returns an HTTP 200 envelope with errors; the underlying REST query returns 409. Retry the same query with bounded retries. An empty token is invalid. The nested `order { saga { status step pivotPassed sagaToken } }` selection remains useful to observe business workflow progress, but is not necessary for obtaining the token or requesting consistency.

A terminal Saga status is not a projection-readiness guarantee by itself. The token is a lower bound, not a historical snapshot or a global consistency guarantee. It covers Delivery creation, not later autonomous delivery transitions; combine `sagaToken` with the Event ID from `startDelivery` or `completeDelivery` if needed. See [the CQRS README](../../event-driven-architecture/event-sourced-cqrs-query-service/README.md#saga-consistency-token-all-effects-of-the-terminal-workflow) for the terminal Integration Event and REST contract.

Run `make demo-saga-consistency-token` from this capstone directory: the creation token returns 200 while the Saga token returns 409, then both return 200 after catch-up. The same behavior can be explored in either GraphQL IDE with the queries above. No extra services or database collections are introduced. **Run `make reset` and `make up` in this directory when upgrading from the old array-token version; reset deletes all local capstone volumes.**


## Application package layout

The two gateway entry points live in `app/strawberry_gateway/main.py` and `app/ariadne_gateway/main.py`; the schema-first SDL is beside the Ariadne entry point. The HTTP adapter shared by both gateways lives in `app/shared/proxy.py`. The backend is still included from Chapter 5 rather than copied.
