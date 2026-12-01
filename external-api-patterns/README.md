# Chapter 6 - External API Patterns

Standalone teaching labs for the **External API Patterns** lecture. Every lab has its own Docker Compose stack, `Makefile`, detailed walkthrough, expected results, code map and failure limitations. The projects are intentionally small and use seeded **in-memory** services; no PostgreSQL, Adminer or messaging broker is required for this chapter.

## Choose a lab

| Lab | Core question | Lecture sections |
| --- | --- | --- |
| [api-gateway-bff](api-gateway-bff/) | What changes when clients use request routing, API Composition and separate mobile/browser BFFs? | API Gateway, BFF, failure handling |
| [graphql-gateway](graphql-gateway/) | How do Strawberry (code-first) and Ariadne (schema-first) expose the same order graph using different schema and resolver implementations? | GraphQL, schemas, nested resolvers, queries and mutations |

## Suggested teaching sequence

1. In `api-gateway-bff`, run `make up && make demo`; compare direct backend calls, API Composition and the two BFF response shapes.
2. Run `make demo-failure` to observe a Kitchen outage: the mobile BFF avoids a dependency that browser composition needs.
3. Stop that stack with `make down` (or leave it running: host ports differ).
4. In `graphql-gateway`, run `make up` and `make ps`. Open the [Strawberry GraphQL IDE](http://localhost:9006/graphql) and [Ariadne GraphQL IDE](http://localhost:9106/graphql). Follow the lab README to explore the schema, execute queries, use variables and observe backend calls.
5. Compare code-first and schema-first resolver implementations, then run `make demo` to check the shared operations.
6. Execute `createOrder` in one IDE, query the returned ID in the other, and explain why the kitchen, delivery and payment fields are `null`.

## Connection to Chapter 5

The Chapter 5 [Event-Sourced CQRS Query Service](../event-driven-architecture/event-sourced-cqrs-query-service/) compares **HTTP API Composition** with a **separately maintained MongoDB read projection**. Chapter 6's gateways use API Composition at **request time**; they are not CQRS materialized views.

Similarly, a **GraphQL gateway** can aggregate responses using live resolvers or read from a CQRS projection, depending on the system design. **GraphQL does not require Event Sourcing, Kafka or a Saga.**

## Getting started

Docker Engine / Docker Desktop with WSL integration and the Docker Compose v2 plugin are required for `make up` and live demos. Python 3 is required for the helper scripts. **Run Make commands from the respective lab directory**, not this parent folder. Ports are listed in each lab README.

No cloud account or connected service is needed. The examples intentionally omit production authentication, durable storage, service discovery and observability; these remain important concepts in the lecture slides.
