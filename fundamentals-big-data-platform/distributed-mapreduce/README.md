# Distributed MapReduce — Parallel Workers and Recovery

Part of [Chapter 7](../README.md). Same Word Count as Lab 1, now split across containers using RabbitMQ and MongoDB. **Not Hadoop**: shared MongoDB replaces a real distributed shuffle/storage engine.

## What this example demonstrates
Independent map tasks, deterministic SHA-256 key partitioning, local combining, map/reduce barrier, worker scaling, at-least-once task delivery, idempotent logical output, skew and recovery.

## Quick Demo (10–15 minutes)

```bash
make demo
```

Runs the same 12-document synthetic Word Count job twice, first with two mapper containers, then with four. Two reducers remain unchanged. Observe the map/reduce phase progression, mapper container names, elapsed time and final word counts. Both runs assert equality with the single-process reference. The expected result is `big: 24, data: 12, cloud: 12`.

**Explain:** input splitting, independent tasks, parallelism and aggregation. A synthetic delay of 0.4 seconds per map task makes overlapping work easier to observe. Timing and actual worker participation depend on scheduling; do not promise a speedup. The cluster remains running with four mappers until `make down`.

To step through manually:

```bash
make up
make run-job COUNT=12 DELAY=0.4
make scale-mappers WORKERS=4
make run-job COUNT=12 DELAY=0.4
make down
```

Inspect RabbitMQ or Mongo Express only as needed. Failed-task replay is an optional follow-up below; SHA-256 partitioning, delivery guarantees and coordinator internals are not required in class.

## Requirements and services
Docker Compose v2 + Make. Coordinator Swagger <http://localhost:8008/docs>; RabbitMQ management <http://localhost:15677> (`lab`/`lab`); Mongo Express <http://localhost:8087>. Local-only demo. Two mapper and two reducer containers by default. Allow several GB of RAM.

## Architecture
```mermaid
flowchart TD
 C[Coordinator] --> MQ[Map queue]
 MQ --> M1[Mapper 1]
 MQ --> M2[Mapper 2]
 M1 --> DB[(MongoDB map outputs)]
 M2 --> DB
 DB --> B{All maps complete?}
 B --> RQ[Reduce queue]
 RQ --> R1[Reducer 0]
 RQ --> R2[Reducer 1]
 R1 --> O[(Logical reduce outputs)]
 R2 --> O
 O --> C
```

## Project structure
`app/model.py` pure partition/reduce functions; `wordcount.py` baseline; `infra.py` queue/persistence adapters; `coordinator.py` job API; `worker.py` consumes tasks; `demo.py` drives the explicit scheduler.

## Advanced Experiments (optional)
1. `make run-job COUNT=40 DELAY=0.1` submits 40 independent documents, advances the map phase, then the reduce phase, and asserts equality with the local baseline. Inspect mapper hostnames and queue activity.
2. `make scale-mappers WORKERS=4`; repeat the same job. Compare elapsed time; synthetic delay makes concurrency visible, not a production benchmark.
3. `make demo-worker-failure` submits slow tasks, stops mapper containers abruptly, restarts two mappers and waits. Broker re-delivers unacknowledged tasks. Outputs use stable `job_id:index` keys and insert-once semantics; duplicate deliveries do not double-count. Stop may occur before a task is received depending on scheduling; for a visible in-flight failure, stop a mapper from another terminal while the slow job runs.
4. `make demo-data-skew` creates a hot key. Inspect `partition_occurrences` and map/reduce documents. All occurrences of a key route to the same partition.
5. Manual recovery: Swagger `POST /jobs/{id}/advance` re-publishes missing tasks; `docker compose run --rm tools python -m app.demo wait` resumes the latest job. Publication is intentionally at-least-once. A separate automatic production scheduler is not implemented.

## What to inspect
MongoDB `distributed.jobs`, `maps`, `reduces`; queue Ready/Unacked counters; `docker compose logs mapper reducer`. A result is complete only after both reducers finish. The API stores word/count pairs as arrays to support arbitrary word keys.

## Limits
Small input embedded in a job document, no data locality, no real network shuffle, one MongoDB/RabbitMQ instance, no HA. Worker retry is unbounded for unexpected errors; reset or inspect logs if a poison task occurs. Multiple containers on one host do not represent separate physical machines.

## Testing and clean up
`make test` runs deterministic pure algorithm tests. `make down` retains data; `make reset` deletes both volumes.

`make run-job` is an integration check: it asserts the distributed result against the local algorithm.
