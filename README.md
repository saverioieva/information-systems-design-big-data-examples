# Information Systems Design and Big Data — Examples

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Hands-on examples for the **Information Systems Design and Big Data** course at
the Polytechnic University of Bari.

This repository complements the lecture slides with small, runnable examples.
The examples are organized by course block; each block focuses on a specific
set of architectural concepts and includes instructions for local experimentation.

## Available course blocks

| Directory | Topics |
|---|---|
| [`LocalStack/`](LocalStack/) | Local AWS emulation with LocalStack; introductory Docker Compose example for experimenting with cloud services without using a real AWS account |
| [`cloud-native-examples/`](cloud-native-examples/) | Docker fundamentals, Twelve-Factor principles, deployment strategies, service models, and monitoring |
| [`cloud-native-principles-examples/`](cloud-native-principles-examples/) | API-first, consumer-first design, persistence, failure isolation, single-concern containers, high observability, container constraints, cohesion/coupling levels, and SOLID principles |
| [`microservices-architecture/`](microservices-architecture/) | Microservice decomposition and service-boundary design; DDD; API evolution and versioning; synchronous REST RPI; Hexagonal Architecture; FastAPI/PostgreSQL adapters; OpenAPI/Swagger tooling; gRPC, Protocol Buffers, code generation, and RPC interaction models |
| [`microservices-coordination-and-orchestration/`](microservices-coordination-and-orchestration/) | Chapter 4: Hexagonal microservices with asynchronous request processing, Transactional Outbox (Python Polling Publisher and Python WAL Tailing → RabbitMQ), Saga choreography/orchestration and isolation, and DDD aggregates |
| [`event-driven-architecture/`](event-driven-architecture/) | Chapter 5: Apache Kafka fundamentals; PostgreSQL CDC with Debezium and Kafka–RabbitMQ integration; aggregate-only vs. Event Sourcing persistence, snapshots, optimistic locking and idempotent message processing; aligned framework-based (`eventsourcing`) Saga choreography and orchestration (payment pivot, compensation, retriable Delivery creation, pseudo-event replies); CQRS with Kafka and MongoDB (clean business view, separate snapshots and processing metadata, local replica-set transactions), optional exact-event and Saga consistency tokens issued at creation, query-side snapshot rebuilds; autonomous event-sourced Delivery lifecycle |
| [`external-api-patterns/`](external-api-patterns/) | Chapter 6: API Gateway, request routing, API Composition, Backends for Frontends (BFF), and partial failure handling; GraphQL gateways with queries, nested resolvers, aliases and mutations; code-first (Strawberry) vs. schema-first (Ariadne) implementations; integrated GraphQL capstone reusing the Chapter 5 Saga, Delivery and CQRS backend |
| [`fundamentals-big-data-platform/`](fundamentals-big-data-platform/) | Chapter 7: Big Data platform fundamentals and architecture; local and distributed MapReduce with Python, RabbitMQ and MongoDB; ETL, Data Lakes, Data Warehouses and Data Marts with PostgreSQL; batch and stream processing with Kafka, stateful aggregations and windowing; Apache Hadoop, HDFS, YARN, replication, data locality and distributed job execution; S3-compatible object storage with SeaweedFS and boto3; decoupled storage and compute with Apache Spark and JupyterLab |

Additional examples may be added as the course progresses.

## Getting started

Clone the repository:

```bash
git clone https://github.com/saverioieva/information-systems-design-big-data-examples.git
cd information-systems-design-big-data-examples
```

Then open the course block you want to study:

- [`LocalStack/LocalStackIntro/`](LocalStack/LocalStackIntro/)
- [`cloud-native-examples/README.md`](cloud-native-examples/README.md)
- [`cloud-native-principles-examples/README.md`](cloud-native-principles-examples/README.md)
- [`microservices-architecture/README.md`](microservices-architecture/README.md)
- [`microservices-coordination-and-orchestration/README.md`](microservices-coordination-and-orchestration/README.md)
- [`event-driven-architecture/README.md`](event-driven-architecture/README.md)
- [`external-api-patterns/README.md`](external-api-patterns/README.md)
- [`fundamentals-big-data-platform/README.md`](fundamentals-big-data-platform/README.md)

The block-level README files contain the recommended sequence, requirements,
and commands for running their examples.

## How to use the examples

1. Follow the order suggested for the selected course block.
2. Run one example at a time.
3. Read the observations and comparison notes before moving to the next example.
4. Stop and clean up the current example before starting another one.

Most examples use Docker Compose. Typical commands are:

```bash
docker compose up -d --build
docker compose ps
docker compose logs
docker compose down -v
```

## Scope

These examples are designed for teaching and local experimentation. They
illustrate architectural concepts but do not represent complete production
configurations.

## Source layout

Application code typically lives under `app/`. Distributed examples group
service-owned code in subpackages and keep shared technical infrastructure
separate. Demo scripts and tests live outside the application package.

Infrastructure-oriented examples may include shared configurations, runtime
environments, datasets, and Jupyter notebooks. Makefiles provide convenient
commands for deployment, experimentation, testing, and cleanup.

## License

This repository is released under the [MIT License](LICENSE).

The source code and accompanying documentation may be freely used, modified, and
redistributed, including for educational, research, and commercial purposes,
provided that the original copyright and license notices are preserved in
accordance with the license terms.

Copyright © 2026 [SisInf Lab](https://swot.sisinflab.poliba.it/), [Polytechnic University of Bari](http://www.poliba.it/).