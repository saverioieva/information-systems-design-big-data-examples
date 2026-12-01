# GraphQL API composition: Strawberry vs. Ariadne

This standalone lab adapts the **dual-gateway example** from the previous course year. It is the hands-on companion to **Chapter 6, GraphQL schema and resolver slides (roughly 18-37)**.

## What you will learn

- Why the client sends **one GraphQL query** even when the gateway makes **several HTTP calls**.
- How a **top-level resolver** fetches an Order and **field resolvers** fetch Kitchen, Delivery and Payment details.
- How **Strawberry (code-first)** and **Ariadne (schema-first)** expose the same API with different implementations.
- Why creating an Order with a GraphQL **mutation** does not imply that downstream services have already created kitchen, delivery or payment records.

> This is a deliberately small, **in-memory** API-composition example. It does **not** implement Event Sourcing, a Saga, a CQRS materialized view, authentication or persistent storage. Those are independent concerns covered by the other chapter labs.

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

Both gateways consume **the same four backend instances**; only schema declaration and resolver registration differ.

| Component | Host URL | Role |
| --- | --- | --- |
| Strawberry | http://localhost:9006/graphql | Python decorators and generated schema |
| Ariadne | http://localhost:9106/graphql | SDL file plus Python resolvers |
| Order Service | http://localhost:8601/docs | Order state, seeded orders `1001`/`1002`, `POST /orders` |
| Kitchen Service | http://localhost:8602/docs | `GET /tickets/{order_id}` |
| Delivery Service | http://localhost:8603/docs | `GET /deliveries/{order_id}` |
| Accounting Service | http://localhost:8604/docs | `GET /payments/{order_id}` |

## Start and run the guided demo

From this directory:

```bash
make up
make ps
make demo
```

If a Docker Compose port is already in use, stop the other chapter stack first; each lab is independently deployable.

`make demo` runs **the same queries against both gateways** and compares their responses. Expect:

1. A request for Order `1001` with **nested kitchen, delivery and payment** data. The GraphQL client uses one HTTP request; the gateways call multiple services behind the scenes.
2. An **aliases** query, retrieving Orders `1001` and `1002` in one request.
3. A `createOrder` **mutation** through each gateway. Each creates a new in-memory Order by calling the Order Service; nested `kitchen` is `null` because the other services are not populated by this toy mutation.
4. A final `PASS` verifying the same data contract between code-first and schema-first implementations.

> Start fresh to reset the seed data: `make down && make up`. Data is in process memory, not PostgreSQL or MongoDB. **Adminer is not used in this lab.**

## Try the same operation manually

Open either GraphQL URL in your browser and run:

```graphql
query {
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

Try changing the selection set to `orderId status` and observe that **only the Order Service is required**: GraphQL does not invoke nested field resolvers for fields that were not requested.

Next run an aliases query:

```graphql
query {
  a: order(orderId: "1001") { orderId status }
  b: order(orderId: "1002") { orderId status payment { amount } }
}
```

And create an order (no kitchen/delivery/accounting records are provisioned):

```graphql
mutation {
  createOrder(items: [{sku: "PIZZA_MARGHERITA", qty: 1}]) {
    orderId
    status
    items { sku qty }
    kitchen { status }
  }
}
```

## Where to follow each code path

| Step in the slides | Strawberry file | Ariadne file |
| --- | --- | --- |
| Define GraphQL types | `graphql_gateway_strawberry/main.py` (`@strawberry.type`) | `graphql_gateway_ariadne/graphql.schema` (`type Order`) |
| Root query `order` | `Query.order()` | `resolve_order()` registered with `@query.field("order")` |
| Nested fields | `Order.kitchen()`, `Order.delivery()`, `Order.payment()` | `@order_type.field("kitchen")` etc. |
| Mutation `createOrder` | `Mutation.createOrder()` | `@mutation.field("createOrder")` |
| Actual write | `order_service/main.py`, `POST /orders` | The **same** `POST /orders` |

**Code-first** generates SDL from Python decorators. **Schema-first** puts SDL in `graphql.schema` and binds resolver functions to fields; it does not mean that Ariadne is a different GraphQL language.

## Important architecture observations

- **GraphQL is not automatically a cache or a CQRS query service.** Here the gateways perform API Composition over HTTP.
- One GraphQL query means **one client-to-gateway round trip**, not necessarily one backend request. Nested resolvers can exhibit **N+1 requests**, for which batching/DataLoader may be appropriate in larger systems.
- A resolver returning `None` for a missing optional backend record produces a `null` nullable field. An unreachable backend can instead produce a GraphQL error (possibly alongside partial data).
- The exercise omits production security: real gateways need access control per operation/field, query-depth and cost limits, timeouts and tracing.

## Diagnose and clean up

```bash
make logs
make test
make down
```

`make test` performs lightweight source/schema/Compose checks without starting Docker. The **real** behavior is verified by `make demo` against the running containers.

To inspect a backend separately, open its `/docs` endpoint above and run `GET /orders/1001`, `GET /tickets/1001`, etc.

## Legacy archive adaptation

The old ZIP had three overlapping projects (`graphql_code_first`, `graphql_schema_first`, `graphql_example`). This lab adopts **`graphql_example`** as the canonical base, fixes the exposed Docker ports, removes redundant stacks, updates old Pydantic `.dict()` calls, and adds a guided comparison. It is a standalone teaching example, not wired to the Chapter 5 Saga infrastructure.
