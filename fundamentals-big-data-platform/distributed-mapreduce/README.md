# Distributed MapReduce — Kafka Partitioned Shuffle

Run commands from this lab directory unless otherwise indicated.

This standalone laboratory accompanies [Chapter 7 — Big Data Platforms: Fundamentals and Architecture](../README.md). It extends [MapReduce Fundamentals](../mapreduce-fundamentals/README.md) from local multiprocessing to independent mapper and reducer containers communicating through Kafka. MongoDB stores input documents, durable intermediate contributions, job metadata and final results. A FastAPI coordinator implements the batch lifecycle explicitly.

## Learning goals

- Distinguish logical map tasks, Kafka partitions, consumer groups and worker processes.
- Follow combined key-value pairs through a distributed, key-partitioned Shuffle.
- Understand the Map barrier and how finite batch processing differs from continuous stream processing.
- Measure scalability on a reproducible workload and observe communication, serialization and persistence overhead.
- Explore offset commits, replay, worker failures and idempotent outputs.

## Architecture

```mermaid
flowchart TD
    C[Client / demo CLI] --> API[FastAPI batch coordinator]
    API -->|Persist dataset and job metadata| DB[(MongoDB)]
    API -->|Document references| IN[Kafka map-input: 8 partitions]
    IN --> M1[Mapper 1]
    IN --> M2[Mapper 2..8]
    DB -->|Read one input document| M1
    DB -->|Read one input document| M2
    M1 -->|Combined pairs keyed by word| OUT[Kafka map-output: 8 partitions]
    M2 -->|Combined pairs keyed by word| OUT
    M1 -->|Confirmed map completion| DB
    M2 -->|Confirmed map completion| DB
    API -->|End markers after map barrier| OUT
    OUT --> R1[Reducer 1]
    OUT --> R2[Reducer 2..8]
    R1 -->|Stage unique pairs, then reduce assigned partitions| DB
    R2 -->|Stage unique pairs, then reduce assigned partitions| DB
    DB -->|Job status and final counts| API
    API --> C
```

| Service | Role | Access |
| --- | --- | --- |
| `kafka` | Kafka 4.1.1 single-node KRaft broker/controller | Host `localhost:29098`; containers `kafka:19092` |
| `kafka-ui` | Topics, partitions, messages, consumer groups and lag | [Kafbat UI](http://localhost:8091) |
| `coordinator` | Dataset creation, scheduling and status | [Swagger UI](http://localhost:8008/docs) |
| `mongo` | Durable application state and input documents | Internal `mongo:27017` |
| `mongo-express` | Inspect database `distributed_kafka` | [Mongo Express](http://localhost:8087) |
| `mapper` | Map, Combine and publish Shuffle records | Consumer group `mapreduce-mappers` |
| `reducer` | Consume, deduplicate and reduce partition records | Consumer group `mapreduce-reducers` |
| `tools` | CLI, assertions and benchmark runner | On-demand container |

### Kafka concepts used in this lab

The broker stores records in topics. Each partition is an ordered log; consumer groups assign partitions to independent workers. The input topic distributes document references, while the output topic routes each word to a fixed partition for Shuffle. Committed offsets record consumption progress; a worker can replay uncommitted records after a failure, so durable contributions must be idempotent. Kafka itself does not execute Map or Reduce.

Kafka 4.1.1 uses **KRaft (Kafka Raft)**, its built-in consensus-based metadata management, without ZooKeeper. Here one container combines the broker and controller roles for a lightweight classroom deployment. The broker serves records; the controller manages cluster metadata. With one broker/controller and replication factor one, this setup has no broker or controller high availability. Multiple mapper/reducer containers demonstrate application-level distributed execution, not a fault-tolerant Kafka cluster.

### Execution lifecycle

1. A dataset contains one MongoDB document per input split. A job references a dataset rather than embedding all text in a single BSON record.
2. The coordinator publishes one record per document to `map-input`, assigning input splits round-robin to eight partitions. Mapper containers share the same consumer group.
3. Each mapper reads its input document, applies Map and a local Combiner, and publishes one record per distinct word in that document to `map-output`. A record contains the job ID, document index, word and partial count. Its Kafka key is the word; the explicit partition is `SHA256(word)[:8] mod 8` interpreted as an unsigned big-endian integer. All occurrences of a word therefore reach the same partition.
4. A mapper marks the task complete in MongoDB only after Kafka confirms delivery, then commits the input offset. Reducers may already be consuming Shuffle records and persisting unique contributions, but do not finalize a partition yet.
5. After all logical maps are complete, the coordinator publishes one end marker to every output partition, including empty partitions. Each marker carries the expected count of unique contributions and word occurrences. Kafka preserves order within a partition, so the marker follows all logically required records for that job.
6. A reducer consumes a partition, stores contributions using stable IDs (`job:document:word`), and on the end marker sums counts by word in Python. It validates expected counts, persists a single result per logical partition and commits the processed offsets. The coordinator merges the disjoint partition results only after all eight have completed.

Map and Shuffle overlap; reducer staging also overlaps Map. The final Reduce operation begins for a partition when its end marker arrives. Kafka handles record transport and partition assignment, not the MapReduce algorithm or batch scheduling. The CLI drives `advance` calls; the coordinator is not an autonomous job scheduler.

### Source code

| File | Responsibility |
| --- | --- |
| [`app/wordcount.py`](app/wordcount.py) | Map, Combine and reference pipeline |
| [`app/datasets.py`](app/datasets.py) | Deterministic samples, synthetic text, sequential reference |
| [`app/model.py`](app/model.py) | Partitioning, Shuffle records, end markers, reduction |
| [`app/infra.py`](app/infra.py) | Kafka clients, delivery confirmations, offset commits, MongoDB indexes |
| [`app/coordinator.py`](app/coordinator.py) | Datasets, batch lifecycle and progress |
| [`app/worker.py`](app/worker.py) | Independent mapper and reducer consumers |
| [`app/demo.py`](app/demo.py) | CLI, group readiness, correctness assertions and benchmarks |
| [`docker-compose.yml`](docker-compose.yml) | Kafka, MongoDB and scalable worker services |

## Quick Demo (10–15 minutes)

From `distributed-mapreduce/`:

```bash
make demo
```

This starts the stack with two mapper and two reducer containers, waits for consumer group assignment and submits 12 small documents. It prints progress only when it changes, followed by compact JSON and a correctness assertion.

```json
{"big": 24, "cloud": 12, "data": 12, "orders": 12}
```

Expected: 12 completed map tasks, eight completed reduce partitions (including empty ones), 60 raw pairs and 48 combined Shuffle records. The eight partition occurrence counts are `[0, 0, 0, 12, 12, 0, 0, 36]`. Container identities and execution times vary. The tiny input is for understanding the workflow, not measuring speedup.

## 1. Start and inspect the stack

```bash
make up
make status
make groups
```

Open Kafbat UI and inspect `map-input` and `map-output` under Topics. Each has eight partitions and replication factor one. Under Consumers, inspect `mapreduce-mappers` and `mapreduce-reducers`. Each group initially contains two workers; a worker may own multiple partitions. Kafka lag is the difference between log-end and committed consumer offsets, not the number of unprocessed logical jobs. Retention preserves messages after consumption.

Open Swagger and Mongo Express. In `distributed_kafka`, collections appear as data is written. The lab uses a single Kafka broker and a single MongoDB instance, not a high-availability deployment.

## 2. Run and inspect the small workload

```bash
make seed COUNT=12
make run-job COUNT=12
make job-status
```

`make seed` persists a dataset and prints its ID. By default `make run-job` creates a fresh sample dataset; reuse a previously generated dataset with `make run-job DATASET_ID=<dataset_id>`. For the sample, these patterns repeat four times:

```text
big data cloud orders
big data cloud orders big
big data cloud orders big big
```

Inspect these collections in Mongo Express, filtering by the printed job ID or dataset ID:

| Collection | Fields | Meaning |
| --- | --- | --- |
| `datasets` | `_id`, `count`, `tokens`, `reference` | Dataset metadata and sequential reference |
| `documents` | `dataset`, `index`, `content` | Individual input splits |
| `jobs` | `dataset`, `input_published`, `end_published` | Batch scheduling state |
| `maps` | `index`, `pairs`, `occurrences`, `worker` | Confirmed map completion and partition metrics |
| `shuffle` | `job`, `index`, `word`, `count`, `partition` | Unique combined contribution per document and word |
| `reduces` | `index`, `result`, `worker` | One final result per partition |

Inspect Kafka messages in `map-output`. The words `big` and `data` always use partition 7; `cloud` uses 3 and `orders` uses 4. End markers use explicit partition numbers. Empty partitions still produce empty results. The total number of records in the topic includes all jobs, markers and possible duplicate deliveries; it is not the same as `shuffled_pairs` in a job's status.

## 3. Scale workers and run a larger workload

```bash
make scale-mappers WORKERS=4
make scale-reducers WORKERS=4
make groups
make run-job MODE=synthetic COUNT=128 WORDS=20000
```

A synthetic job contains 2.56 million words with a vocabulary of 256 keys by default. `COUNT` specifies the number of documents in `run-job` and `seed`; `WORDS` specifies words per document. The same seed gives the same text as Lab 1. Worker containers and logical tasks are independent: increasing workers does not change the eight partitions or the input documents. With more than eight consumers in a group, extra consumers would be idle.

Use `make job-status JOB_ID=<job_id>` to inspect a particular run. The API returns all results; the run CLI only previews the first ten keys if there are more than twenty distinct words.

## 4. Benchmark distributed execution

```bash
# Smaller experiment: 2.56 million words, one repeat per configuration
make benchmark DOCUMENTS=128 WORDS=20000 WORKER_COUNTS=1,2,4 REPEATS=1

# Default: 12.8 million words, same input as Lab 1
make benchmark
```

The default benchmark generates 256 documents × 50,000 words with seed 42, then reuses that dataset for every run. The configurations are 1, 2, 4 and 8 mapper containers **and the same number of reducer containers**. Eight logical partitions per topic remain fixed. Each configuration waits for both consumer groups to stabilize before submitting jobs, and runs three repetitions. Every result must equal the sequential reference. Dataset creation, worker startup and group stabilization are outside the measured interval; Kafka delivery, MongoDB reads/writes, scheduling and offset processing on the critical path are included. Total time ends when the last partition result is persisted, not when all offsets have necessarily committed.

The final table reports the medians:

| Column | Meaning |
| --- | --- |
| `N` | Number of workers **per role** (2N total) |
| `Map+send` | Time from input publication start until last map completion |
| `Tail` | Time from last map completion until final partition result; includes barrier scheduling and remaining Shuffle/Reduce |
| `Total` | End-to-end job execution time |
| `Speedup` | Total for 1+1 workers / total for N+N workers |
| `Efficiency` | Speedup / N, expressed as a percentage |
| `Map used`, `Reduce used` | Median number of distinct worker hostnames that recorded completed logical tasks |

Map, Shuffle and staging overlap, so the benchmark does not claim independent sequential phase durations. Medians of individual columns need not sum to the median total. More workers may be slower because of broker and database contention, partition skew, container resource limits and message/offset overhead. No artificial task delay is used. Compare with the local benchmark from Lab 1 using the same `DOCUMENTS`, `WORDS` and `SEED`; local multiprocessing and distributed processing measure different execution architectures. The distributed speedup baseline is one mapper plus one reducer, **not** the single-process time from Lab 1.

The benchmark keeps jobs, staged records and Kafka logs for inspection. Run one stack at a time; on limited-memory Docker hosts start with `WORKER_COUNTS=1,2,4 REPEATS=1`. The 8+8 configuration can be resource-intensive. Keep sufficient disk space for repeated runs and clean up with `make reset` when no longer needed.

## 5. Submit a job using the API

Open Swagger, call `POST /jobs` with inline text:

```json
{
  "documents": ["big data big", "data cloud", "orders cloud data"]
}
```

Copy the returned job ID. Call `POST /jobs/{jid}/advance` to publish input references. Poll `GET /jobs/{jid}`. Once all maps are complete, call `advance` again to publish the end markers. Poll until `state` is `complete`. Expected result: `big: 2`, `cloud: 2`, `data: 3`, `orders: 1`.

For larger generated data, use `POST /datasets` followed by `POST /jobs` with `{"dataset_id":"..."}`. `GET /datasets/{did}` returns metadata and reference counts. `make resume JOB_ID=<job_id>` automatically advances a submitted job and verifies its result. Only one coordinator process is intended in this lab; its in-process lock serializes advance calls.

## 6. Explore replay, failures and data skew

### Worker failure

```bash
make demo-worker-failure
make job-status
make groups
docker compose logs mapper
```

The job requests a one-time fault injection. One mapper deliberately exits after Kafka confirms its Shuffle records but **before** its logical map completion is stored and before committing its input offset. Docker's `restart: on-failure` restarts it. The input record can be replayed and the mapper publishes its contributions again. Reducers store contributions by `job:document:word` using insert-if-absent semantics; duplicate delivery cannot increase the count. The fault is registered once per job in the `failures` collection. The final result must still equal the reference (`big: 79`, `cloud: 40`, `data: 40`, `orders: 40`).

The producer's idempotence handles producer retries within a session, not application-level replay across a crash. Consumers commit only after confirmed downstream publication/durable writes. The design is at-least-once delivery with idempotent application outputs, not a cross-system exactly-once transaction. The experiment demonstrates mapper failure only; broker, coordinator and database disaster recovery are outside this lab.

### Data skew

```bash
make demo-data-skew COUNT=40
```

Each document contains 30 occurrences of `big` and one of `data`. Both keys hash to partition 7; the result is `big: 1200`, `data: 40`, and the partition occurrence distribution is `[0, 0, 0, 0, 0, 0, 0, 1240]`. Combining reduces record volume but does not change the key assignment. More workers cannot split a single logical partition between simultaneous consumers in the same group.

## Testing and cleanup

```bash
make test
make status
make logs
make down
```

Unit tests verify deterministic datasets, partitioning, combined counts, empty partitions, expected marker counts, replay deduplication semantics and CLI output. `make demo`, `make benchmark` and `make demo-worker-failure` perform integration assertions against the reference. If a job stalls, inspect group lag, worker logs and job status, then use `make resume`. Unexpected consumer failures stop the process so uncommitted records can be retried on restart; persistent malformed records or infrastructure errors require diagnosis rather than unlimited retries.

`make down` retains MongoDB and Kafka volumes. `make reset` removes the current lab's volumes and job history. Do not delete Kafka offsets or topic data independently of MongoDB if you need to resume existing jobs. These are localhost-only teaching services without production authentication.

This lab models distributed execution through independent container processes on one Docker host. It is not Hadoop: it has no HDFS data locality, distributed broker replication, production sort/merge Shuffle or autonomous scheduler. Lab 4 uses Kafka for continuously arriving events and windowing, while this lab explicitly marks the completion of a bounded batch.

See [chapter validation notes](../VALIDATION.md) for completed static/unit checks and integration checks still required on a Docker host.
