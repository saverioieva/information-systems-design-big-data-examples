# Chapter 6 - External API Patterns

Standalone teaching labs for the **External API Patterns** lecture. Every lab has its own Docker Compose stack, `Makefile`, detailed walkthrough, expected results, code map and failure limitations. The first two projects use seeded **in-memory** services; no database or message broker is needed for them. The third is a capstone that reuses the Chapter 5 Saga + CQRS stack, with its own separate Compose project.

## Choose a lab

| Lab | Core question | Lecture sections |
| --- | --- | --- |
| [api-gateway-bff](api-gateway-bff/) | What changes when clients use request routing, API Composition and separate mobile/browser BFFs? | API Gateway, BFF, failure handling |
| [graphql-gateway](graphql-gateway/) | How do Strawberry (code-first) and Ariadne (schema-first) expose the same order graph using different schema and resolver implementations? | GraphQL, schemas, nested resolvers, queries and mutations |
| [graphql-saga-cqrs](graphql-saga-cqrs/) | How do the same GraphQL operations work against the event-sourced Saga, Delivery workflow and CQRS read model from Chapter 5? | GraphQL queries and mutations, API Composition, CQRS, eventual consistency tokens |

## Suggested teaching sequence

1. In `api-gateway-bff`, run `make up && make demo`; compare direct backend calls, API Composition and the two BFF response shapes.
2. Run `make demo-failure` to observe a Kitchen outage: the mobile BFF avoids a dependency that browser composition needs.
3. Stop that stack with `make down` (or leave it running: host ports differ).
4. In `graphql-gateway`, run `make up` and `make ps`. Open the [Strawberry GraphQL IDE](http://localhost:9006/graphql) and [Ariadne GraphQL IDE](http://localhost:9106/graphql). Follow the lab README to explore the schema, execute queries, use variables and observe backend calls.
5. Compare code-first and schema-first resolver implementations, then run `make demo` to check the shared operations.
6. Execute `createOrder` in one IDE, query the returned ID in the other, and explain why the kitchen, delivery and payment fields are `null`.
7. Stop the preceding Chapter 5 CQRS stack if running. In `graphql-saga-cqrs`, run `make up` and follow the guided GraphQL IDE walkthrough: create an order, compare live nested resolvers and the CQRS projection, compare optional exact-event and Saga consistency tokens issued at creation, advance the Delivery lifecycle, observe pre-pivot compensation, post-pivot forward recovery and partial failures.

## Connection to Chapter 5

The Chapter 5 [Event-Sourced CQRS Query Service](../event-driven-architecture/event-sourced-cqrs-query-service/) compares **HTTP API Composition** with a **separately maintained MongoDB read projection**. The introductory gateways use API Composition at **request time**; the capstone exposes both live API Composition and a separately maintained CQRS projection.

The reused command-side backend uses Python `eventsourcing` (9.4.4) for its independent PostgreSQL Event Stores, aggregate replay and snapshots, with a recorder extension that commits events, Inbox and Outbox atomically. The Query Service maintains a clean `order_history` business view, periodic `aggregate_snapshots`, `projection_metadata` and `projection_checkpoints` from incremental Kafka Integration Events. Its single-node MongoDB replica set provides local atomic transactions. The GraphQL capstone reuses this exact backend and requires `make reset` in its own directory before upgrading from the old embedded-document layout (all capstone volumes are deleted; no migration). Both capstone gateways expose optional `eventId` and `sagaToken` arguments for `orderView`. Both scalar tokens are returned directly by `createOrder` and initially have the same OrderCreated Event ID. The first checks one specific Integration Event; the second checks the terminal Integration Event and all effects of the Saga, including compensation, using only the local Query Service. They can be used independently or together; without either, reads remain eventually consistent. Run `make demo-saga-consistency-token` to distinguish business completion from projection catch-up. See the [Chapter 5 implementation notes](../event-driven-architecture/README.md#event-sourcing-with-reliable-messaging) for storage details and volume compatibility.

Similarly, a **GraphQL gateway** can aggregate responses using live resolvers or read from a CQRS projection, depending on the system design. **GraphQL does not require Event Sourcing, Kafka or a Saga.**

## Getting started

Docker Engine / Docker Desktop with WSL integration and the Docker Compose v2 plugin (2.20.3 or later for the capstone) are required for `make up` and live demos. Python 3 is required for the helper scripts. **Run Make commands from the respective lab directory**, not this parent folder. Ports are listed in each lab README.

No cloud account or connected service is needed. The introductory examples omit durable storage; all examples intentionally omit production authentication, full service discovery and observability; these remain important concepts in the lecture slides.

## Source layout

Each example groups backend services, gateways and shared HTTP adapters inside `app/`. Tests and demo scripts remain outside the application package. Existing Docker Compose service names and ports are unchanged.
