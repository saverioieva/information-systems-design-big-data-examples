# GraphQL API Composition: Strawberry vs. Ariadne

This standalone lab accompanies **Chapter 6 — External API Patterns**. It follows the lecture's progression from GraphQL schemas and queries to nested resolvers, mutations and code-first versus schema-first development.

## Learning goals

- Use a browser-based GraphQL IDE to explore a schema, write operations, supply variables and inspect JSON responses.
- Understand how a GraphQL gateway performs **API Composition** across independent REST services.
- Distinguish root resolvers, nested field resolvers and default field resolution.
- Compare aliases, list queries, nullable fields and mutations.
- Implement the same order-domain operations using **Strawberry (code-first)** and **Ariadne (schema-first)**.

The lab uses seeded in-memory data. It does not require databases, a message broker, Event Sourcing, Sagas or CQRS.

## Architecture

```mermaid
flowchart TD
  C[Client / GraphQL IDE] --> S[Strawberry :9006]
  C --> A[Ariadne :9106]
  S --> O[Order Service]
  A --> O
  S --> K[Kitchen Service]
  A --> K
  S --> D[Delivery Service]
  A --> D
  S --> P[Accounting Service]
  A --> P
```

The two gateways share the **same four backend instances**. They are alternative implementations, not successive stages of one request. The client chooses one gateway; that gateway calls the required REST services. Both expose equivalent order-domain operations, although their exact GraphQL type definitions differ (see [schema comparison](#schema-comparison)).

| Component | Browser URL | Role |
| --- | --- | --- |
| Strawberry | [GraphiQL](http://localhost:9006/graphql) | Code-first gateway |
| Ariadne | [GraphQL IDE](http://localhost:9106/graphql) | Schema-first gateway |
| Order Service | [Swagger UI](http://localhost:8601/docs) | `GET /orders/{order_id}`, `POST /orders` |
| Kitchen Service | [Swagger UI](http://localhost:8602/docs) | `GET /tickets/{order_id}` |
| Delivery Service | [Swagger UI](http://localhost:8603/docs) | `GET /deliveries/{order_id}` |
| Accounting Service | [Swagger UI](http://localhost:8604/docs) | `GET /payments/{order_id}` |

## 1. Start the lab and open the GUI

Run from the `graphql-gateway/` directory:

```bash
make up
make ps
```

The stack starts six containers (two gateways and four backend services). Wait until they are running; if a page is unavailable, inspect `make logs` and retry. Without Make, use `docker compose up -d --build` and `docker compose ps`.

Open [Strawberry — http://localhost:9006/graphql](http://localhost:9006/graphql) in one browser tab and [Ariadne — http://localhost:9106/graphql](http://localhost:9106/graphql) in another. Strawberry explicitly enables GraphiQL; Ariadne serves its configured default browser explorer. These are **interactive GraphQL clients**, not order-management frontends. The same URLs accept GraphQL HTTP POST requests from scripts.

### Using the graphical interface

1. In the **query editor**, remove any sample operation and paste a query from the sections below.
2. Select the **Run/Execute** (triangle/play) button. If the editor contains several named operations, select the operation to execute. The keyboard shortcut may depend on the IDE version.
3. Inspect the **response panel**: the JSON `data` object contains only the requested fields; `errors`, when present, describes validation or execution failures.
4. Open **Docs / Schema** (the documentation explorer) and inspect `Query`, `Mutation`, `Order`, `OrderItemInput`, `KitchenTicket`, `Delivery` and `Payment`. Follow field links to inspect arguments, return types and nullability (`!`). Use editor autocomplete to discover fields available on the current type.
5. Open **Variables / Query Variables** to supply a separate JSON object for a parameterized operation. Do not paste the variables JSON into the GraphQL editor.
6. Repeat the same operation on the other gateway and compare the results. For ID variables, adapt the declared type as explained in section 5.

The names and placement of IDE controls may vary slightly by version. For REST endpoints, use the backend Swagger UI instead: expand the operation, select **Try it out**, enter the ID and select **Execute**. Swagger UI is not enabled on the Strawberry GraphQL gateway.

### Observe backend HTTP requests while using the GUI

Keep a second terminal open in the lab directory:

```bash
docker compose logs -f --tail=0 order kitchen delivery accounting
```

Execute the examples one at a time in the GUI. Watch which backend access logs appear. Stop following logs with `Ctrl+C` (this does not stop the stack). Opening schema documentation may send introspection requests to the GraphQL gateway; those requests do not need order data from the backends.

## 2. Explore the schema and run a minimal query

A GraphQL schema is the contract describing available types, fields, arguments and operations. The **root `Query` type** exposes read operations, while **root `Mutation`** exposes write operations. The type `Order` represents an object in the API graph; its fields can reference other objects and lists.

The actual lab uses `order(orderId: ...)`, `orders(orderIds: ...)` and `createOrder(items: ...)`. Unlike the broader FTGO examples in the lecture slides, this lab has no `Consumer` or `Restaurant` GraphQL types or `consumerId`/`restaurantId` mutation arguments.

Paste this operation into either GUI:

```graphql
query BasicOrder {
  order(orderId: "1001") {
    orderId
    status
  }
}
```

Expected response:

```json
{
  "data": {
    "order": {
      "orderId": "1001",
      "status": "CONFIRMED"
    }
  }
}
```

`BasicOrder` is the operation name; `order` is a root field; `orderId` inside parentheses is an argument; the braces define the **selection set**. The root resolver sends `GET /orders/1001` to Order Service. The GraphQL engine resolves `orderId` and `status` from the returned object and includes just those fields in its output. The kitchen, delivery and accounting services are **not called**.

The Order Service's underlying REST response also contains `items`; not requesting them in GraphQL does not change what that REST endpoint returns. Field selection avoids sending unnecessary data to the GraphQL client and, for unrequested nested resolver fields, avoids the corresponding service calls.

## 3. Nested queries and API Composition

Replace the previous operation with:

```graphql
query OrderDetails {
  order(orderId: "1001") {
    orderId
    status
    items { sku qty }
    kitchen { status chef }
    delivery { status etaMinutes }
    payment { status amount }
  }
}
```

Expected response (JSON object key order is not significant):

```json
{
  "data": {
    "order": {
      "orderId": "1001",
      "status": "CONFIRMED",
      "items": [
        { "sku": "PIZZA_MARGHERITA", "qty": 1 },
        { "sku": "COLA_CAN", "qty": 2 }
      ],
      "kitchen": { "status": "IN_PREP", "chef": "Mario" },
      "delivery": { "status": "PICKED_UP", "etaMinutes": 25 },
      "payment": { "status": "PAID", "amount": 21.5 }
    }
  }
}
```

### How the resolver tree executes

```mermaid
flowchart TD
  Q[Query.order] --> O[GET /orders/1001]
  O --> R[Order parent object]
  R --> F[orderId, status, items: local fields]
  R --> K[Order.kitchen resolver]
  R --> D[Order.delivery resolver]
  R --> P[Order.payment resolver]
  K --> K1[GET /tickets/1001]
  D --> D1[GET /deliveries/1001]
  P --> P1[GET /payments/1001]
  F --> J[Assembled GraphQL data]
  K1 --> J
  D1 --> J
  P1 --> J
```

1. GraphQL parses and validates the operation against the schema.
2. `Query.order` retrieves the order from Order Service and returns the parent `Order` object.
3. `orderId`, `status` and `items` are resolved directly from this parent object; no additional HTTP call is needed for `items`.
4. The selected `kitchen`, `delivery` and `payment` fields have custom asynchronous resolvers. Each reads the parent order ID and calls its corresponding backend. Independent sibling resolvers can run concurrently; they need not execute in the order written in the query.
5. GraphQL recursively selects the requested fields from each returned object and assembles the JSON result.

| GraphQL field | Data source | Backend HTTP operation |
| --- | --- | --- |
| `Query.order` | Order Service | `GET /orders/1001` |
| `Order.items` | Parent Order | None (already retrieved) |
| `Order.kitchen` | Kitchen Service | `GET /tickets/1001` |
| `Order.delivery` | Delivery Service | `GET /deliveries/1001` |
| `Order.payment` | Accounting Service | `GET /payments/1001` |

The client sends **one request**, but the gateway sends **four backend requests**. This is request-time API Composition, not a materialized CQRS view.

**GUI exercise:** Remove `kitchen` and `payment` from the selection set and run again. Compare the response and the logs: only Order and Delivery should receive requests. Add `address` or `rider` under `delivery` using autocomplete; the gateway still needs just one Delivery call for that order. This demonstrates how different clients can select different views of the same API graph.

## 4. Aliases and list queries

### Aliases: different arguments for the same field

```graphql
query CompareOrders {
  first: order(orderId: "1001") {
    orderId
    status
    payment { amount }
  }
  second: order(orderId: "1002") {
    orderId
    status
    payment { amount }
  }
}
```

Expected response:

```json
{
  "data": {
    "first": { "orderId": "1001", "status": "CONFIRMED", "payment": { "amount": 21.5 } },
    "second": { "orderId": "1002", "status": "PREPARING", "payment": { "amount": 9.9 } }
  }
}
```

`first` and `second` are aliases (response keys), not new schema fields. They allow separate invocations of `order` with different arguments in a single operation. Without aliases, the two selections of `order` with conflicting arguments fail validation. Here two Order calls and two Accounting calls are expected.

### List query: multiple objects with a common selection set

```graphql
query BatchOrders {
  orders(orderIds: ["1001", "1002"]) {
    orderId
    status
    delivery { status etaMinutes }
  }
}
```

Expected response:

```json
{
  "data": {
    "orders": [
      { "orderId": "1001", "status": "CONFIRMED", "delivery": { "status": "PICKED_UP", "etaMinutes": 25 } },
      { "orderId": "1002", "status": "PREPARING", "delivery": null }
    ]
  }
}
```

The root `orders` resolver uses `asyncio.gather()` to fetch the requested orders concurrently. It is not a single bulk REST call. Each returned Order then gets its own selected field resolvers. There is no delivery record for `1002`; the Delivery Service returns 404, and the resolver returns `None`, which becomes `null`. The batch resolver also skips missing orders and connection exceptions for individual root requests; other unsuccessful HTTP responses can raise errors.

With N returned orders and one selected remote nested field, the gateway may make N additional service requests. This is the **N+1 pattern** in resolver execution; batching and request-scoped DataLoader caching are possible optimizations but are not implemented here.

## 5. Named operations and GUI variables

Variables separate the operation structure from runtime input values, making queries reusable without building GraphQL strings dynamically.

In the Strawberry GUI, paste:

```graphql
query OrderById($id: String!) {
  order(orderId: $id) {
    orderId
    status
    kitchen { status }
  }
}
```

In the Ariadne GUI, use the same operation but declare `$id: ID!` instead:

```graphql
query OrderById($id: ID!) {
  order(orderId: $id) {
    orderId
    status
    kitchen { status }
  }
}
```

In the **Variables / Query Variables** panel of either GUI, enter:

```json
{
  "id": "1001"
}
```

Execute, then change only the variable to `"1002"` and execute again. The query stays unchanged. `!` means the input cannot be null. Using `String!` in the Ariadne operation or `ID!` in the Strawberry operation fails variable type validation, even though the same quoted literal works in both gateways.

## 6. Mutations: create an Order and resolve the returned fields

GraphQL mutations perform writes through the selected root mutation resolver. The result is still an object whose fields are selected and resolved just like query results.

Paste this operation into either GUI:

```graphql
mutation CreateNewOrder($items: [OrderItemInput!]!) {
  createOrder(items: $items) {
    orderId
    status
    items { sku qty }
    kitchen { status }
    delivery { status etaMinutes }
    payment { status amount }
  }
}
```

In the variables panel, paste:

```json
{
  "items": [
    { "sku": "PIZZA_MARGHERITA", "qty": 1 },
    { "sku": "COLA_CAN", "qty": 2 }
  ]
}
```

Execute once. On a fresh Order Service (before running `make demo` or other mutations), the response is:

```json
{
  "data": {
    "createOrder": {
      "orderId": "2000",
      "status": "CONFIRMED",
      "items": [
        { "sku": "PIZZA_MARGHERITA", "qty": 1 },
        { "sku": "COLA_CAN", "qty": 2 }
      ],
      "kitchen": null,
      "delivery": null,
      "payment": null
    }
  }
}
```

The ID increases on each successful creation. Re-executing the mutation creates another order; it is not an idempotent read.

### Mutation execution workflow

1. GraphQL validates the `OrderItemInput` list (`sku: String!`, `qty: Int!`).
2. The root `createOrder` resolver transforms the input into a JSON REST payload and sends `POST /orders` to Order Service.
3. Order Service allocates a new ID, stores the order in memory and returns the created object with status `CONFIRMED`.
4. GraphQL resolves the selected fields of the returned Order. `orderId`, `status` and `items` are local; `kitchen`, `delivery` and `payment` call their corresponding backends using the new ID.
5. Those backends have no records for newly created orders and respond with 404. The nullable fields become `null` **without GraphQL errors**. Order creation itself succeeded.

The GraphQL mutation does not create kitchen tickets, deliveries or payments and does not coordinate a distributed transaction. No event is published in this exercise. GraphQL is the API layer; business workflow coordination would be a separate design concern.

**GUI exercise:** Copy the new `orderId`, switch to the other gateway tab and run the `OrderById` query from section 5 with that ID. Alternatively use `OrderDetails` from section 3 with the new literal ID. The order is visible through both gateways because they share the same Order Service. You can also inspect it in Order Service's Swagger UI. Running the mutation again in the other tab creates a *different* order.

## 7. Code-first and schema-first: connect schema to resolvers

### Schema comparison

| Concern | Strawberry — code-first | Ariadne — schema-first |
| --- | --- | --- |
| Schema definition | Python classes and type annotations | SDL in `app/graphql_gateway_ariadne/graphql.schema` |
| Root query argument | `orderId: String!` | `orderId: ID!` |
| Multiple IDs | `orderIds: [String!]!` | `orderIds: [ID!]!` |
| Order scalar fields | e.g. `orderId: String!`, `status: String!` | e.g. `orderId: ID`, `status: String` |
| Items | `[OrderItem!]!` | `[OrderItem]` |
| Nested objects | Nullable | Nullable |
| Mutation input | `@strawberry.input` | SDL `input OrderItemInput` |

The implementations expose the same domain graph and return matching data for the shared example queries. They do **not** have identical schemas: ID scalar types and nullability constraints differ. The SDL and IDE documentation are the authoritative contracts for each gateway.

### Strawberry: generate the schema from Python

In `app/graphql_gateway_strawberry/main.py`, the GraphQL object type is defined using Python annotations:

```python
@strawberry.type
class OrderItem:
    sku: str
    qty: int
```

The `Order` type declares `orderId`, `status` and `items`, plus asynchronous methods decorated with `@strawberry.field`. The root `Query.order()` fetches the Order, converts JSON into typed `OrderItem` and `Order` objects, and returns it. For nested fields, the parent is available as `self`; for example, `Order.kitchen()` uses `self.orderId` in the Kitchen Service URL. `Optional[KitchenTicket]` makes the field nullable. `@strawberry.mutation` registers `Mutation.createOrder()`.

Finally, `strawberry.Schema(query=Query, mutation=Mutation)` creates the executable schema and `GraphQLRouter` exposes it at `/graphql`.

### Ariadne: define the schema first, then bind Python resolvers

The SDL file declares (excerpt):

```graphql
type Query {
  order(orderId: ID!): Order
  orders(orderIds: [ID!]!): [Order!]!
}

type Mutation {
  createOrder(items: [OrderItemInput!]!): Order!
}
```

`Order` in the SDL also declares the `kitchen`, `delivery` and `payment` fields. In `app/graphql_gateway_ariadne/main.py`, `QueryType()`, `MutationType()` and `ObjectType("Order")` register resolver functions via decorators such as `@query.field("order")` and `@order_type.field("kitchen")`.

The root `resolve_order()` returns a Python dictionary matching the schema. `resolve_order_kitchen(obj, info)` obtains the parent ID using `obj.get("orderId")`. The `obj` argument is the resolved parent object; `info` contains execution context and field metadata. Fields with matching dictionary keys can be resolved by default. `make_executable_schema(type_defs, query, mutation, order_type)` combines SDL and resolvers, and the ASGI `GraphQL` application serves requests.

### Where to follow each code path

| Step in the lecture | Strawberry (`app/graphql_gateway_strawberry/main.py`) | Ariadne (`app/graphql_gateway_ariadne/main.py` unless noted) |
| --- | --- | --- |
| Define types | `@strawberry.type` and `@strawberry.input` | `app/graphql_gateway_ariadne/graphql.schema` |
| Root query | `Query.order()` | `resolve_order()` |
| List query | `Query.orders()` | `resolve_orders()` |
| Kitchen resolver | `Order.kitchen()` | `resolve_order_kitchen()` |
| Delivery resolver | `Order.delivery()` | `resolve_order_delivery()` |
| Payment resolver | `Order.payment()` | `resolve_order_payment()` |
| Root mutation | `Mutation.createOrder()` | `resolve_create_order()` |
| Actual write | `app/order_service/main.py`, `create_order()` | Same shared Order Service |

The underlying interaction pattern is identical: schema validation, root resolution, optional nested resolution and response assembly. The difference is where the contract is authored and how resolver functions are connected to it.

## 8. Validation, missing data and partial failures

Use the IDE to distinguish three cases:

- **Invalid query:** run `query { order(orderId: "1001") { orderId totalPrice } }`, where `totalPrice` is not declared in the schema. Validation returns an `errors` entry before resolvers execute.
- **Missing record:** run `query { order(orderId: "9999") { orderId } }`. The Order Service returns 404; the root resolver returns `None`, giving `data.order: null` without a GraphQL error.
- **Unavailable backend:** stop Kitchen with `docker compose stop kitchen`, then run `OrderDetails`. The Kitchen resolver raises an HTTP connection error or timeout; because `kitchen` is nullable, expect `data.order.kitchen: null` together with an `errors` entry whose path identifies the failed field. Other selected data can still be returned. Exact error text depends on the gateway. Restore Kitchen with `docker compose start kitchen`.

GraphQL clients must inspect the response body, not just the HTTP status code. A successful HTTP exchange can contain GraphQL execution errors and partial data. Nullable fields allow errors to remain local; non-null fields may propagate errors to a parent object. The gateways use HTTP timeouts, not a complete Circuit Breaker implementation.

## 9. Automated demo, tests and cleanup

```bash
make demo
```

The script sends the same nested and alias queries to both gateways and compares their returned data, then creates a separate order through each gateway and checks that the new order has no kitchen record. A final `PASS` confirms the checked operations, not full schema equivalence. The demo changes the in-memory Order Service state.

```bash
make test
make logs
make down
```

`make test` performs lightweight source/schema/Compose checks without Docker. `make demo` requires the running containers. Restart the lab with `make down && make up` to restore the initial seeded orders and counter. No database or Adminer is required.

## Scope and limitations

- The gateway performs live API Composition, not CQRS, caching or Event Sourcing.
- The services are deliberately small and in memory; no distributed write workflow is implemented.
- Production GraphQL APIs also need authentication, field-level authorization, query cost/depth limits, batching, tracing and an explicit resilience strategy.
- In this teaching environment, backend REST ports and GraphQL IDEs are intentionally exposed to make the interactions observable.

## Application package layout

All application packages are under `app/`, with a dedicated directory for each backend service and gateway. Service-specific Dockerfiles and requirements remain beside the corresponding implementation. Demo scripts and tests stay outside `app/`.
