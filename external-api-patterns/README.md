# Chapter 6 - External API Patterns

Standalone teaching labs for the **External API Patterns** lecture. Every lab has its own Docker Compose stack, `Makefile`, detailed walkthrough, expected results, code map and failure limitations. The projects are intentionally small and use seeded **in-memory** services; no PostgreSQL, Adminer or messaging broker is required for this chapter.

## Choose a lab

| Lab | Core question | Lecture sections |
| --- | --- | --- |
| [api-gateway-bff](api-gateway-bff/) | What changes when clients use request routing, API Composition and separate mobile/browser BFFs? | API Gateway, BFF, failure handling (slides 2-17) |
| [graphql-gateway](graphql-gateway/) | How do Strawberry (code-first) and Ariadne (schema-first) expose the same GraphQL graph with different resolver implementations? | GraphQL, nested resolvers, mutations (slides 18-37) |

## Suggested teaching sequence

1. In `api-gateway-bff`, run `make up && make demo`; compare direct backend calls, API Composition and the two BFF response shapes.
2. Run `make demo-failure` to observe a Kitchen outage: the mobile BFF avoids a dependency that browser composition needs.
3. Stop that stack with `make down` (or leave it running: host ports differ).
4. In `graphql-gateway`, run `make up && make demo`; compare code-first and schema-first responses to identical queries.
5. Edit a GraphQL selection set to ask for fewer nested fields, then inspect the resolver source code.
6. Create an Order with `createOrder` and explain why the Kitchen field is initially `null`.

## Connection to Chapter 5

The Chapter 5 [Event-Sourced CQRS Query Service](../event-driven-architecture/event-sourced-cqrs-query-service/) compares **HTTP API Composition** with a **separately maintained MongoDB read projection**. Chapter 6's gateways use API Composition at **request time**; they are not CQRS materialized views.

Similarly, a **GraphQL gateway** can aggregate responses using live resolvers or read from a CQRS projection, depending on the system design. **GraphQL does not require Event Sourcing, Kafka or a Saga.**

## Source of the examples

The `graphql.zip` supplied from a previous academic year contained duplicate single-gateway projects and a combined dual-gateway example. The combined example was used as the basis for `graphql-gateway`; its four small backend services were also reused for `api-gateway-bff`. Redundant copies were not retained.

## Getting started

Docker Engine / Docker Desktop with WSL integration and the Docker Compose v2 plugin are required for `make up` and live demos. Python 3 is required for the helper scripts. **Run Make commands from the respective lab directory**, not this parent folder. Ports are listed in each lab README.

No cloud account or connected service is needed. The examples intentionally omit production authentication, durable storage, service discovery and observability; these remain important concepts in the lecture slides.
