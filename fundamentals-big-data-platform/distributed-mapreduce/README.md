# Distributed MapReduce — Parallel Word Count

This standalone lab accompanies [Chapter 7 — Fundamentals of a Modern Big Data Platform](../README.md). It extends the Word Count programming model to independent mapper and reducer processes. RabbitMQ delivers tasks, MongoDB stores job state and intermediate results, and a FastAPI coordinator exposes progress and final counts.

## Learning goals

- Distinguish input splits, map tasks, reducer partitions and worker processes.
- Observe how multiple mapper containers execute tasks concurrently.
- Follow intermediate key-value pairs through deterministic partitioning and reduction.
- Compare distributed results against a sequential reference implementation.
- Explore the relationship between task acknowledgments, retries and idempotent outputs.

## Architecture

```mermaid
flowchart TD
    C[Client / demo CLI] -->|Submit and advance job| API[FastAPI coordinator]
    API -->|Job and progress| DB[(MongoDB)]
    API --> MQ[map.tasks queue]
    subgraph MAP[Mapper containers]
        M1[Mapper 1]
        M2[Mapper 2]
        M3[Additional mappers]
    end
    MQ --> M1
    MQ --> M2
    MQ --> M3
    M1 -->|Partitioned outputs| DB
    M2 --> DB
    M3 --> DB
    API -->|After all map outputs exist| RQ[reduce.tasks queue]
    subgraph RED[Reducer containers]
        R1[Reducer worker 1]
        R2[Reducer worker 2]
    end
    RQ --> R1
    RQ --> R2
    DB -->|Read assigned partition| R1
    DB -->|Read assigned partition| R2
    R1 -->|Persist result| DB
    R2 --> DB
    DB -->|Completed partitions| API
    API -->|Final counts| C
```

The queues `map.tasks` and `reduce.tasks` belong to the same RabbitMQ broker. All workers of a role compete for messages on the corresponding queue. A mapper container is a worker process, not a single map task: it can execute many tasks over its lifetime. Each document is one logical input split in this example. Reducer tasks operate on partitions, which may contain several keys.

| Component | Role | Access |
| --- | --- | --- |
| `coordinator` | Job creation, task publication, progress and final result | [Swagger UI](http://localhost:8008/docs) |
| `rabbitmq` | Durable queues and task delivery | [RabbitMQ Management](http://localhost:15677), `lab` / `lab` |
| `mongo` | Jobs, mapped outputs and reduced outputs | Internal `mongo:27017` |
| `mongo-express` | Inspect documents and intermediate state | [Mongo Express](http://localhost:8087) |
| `mapper` | Consume map tasks, combine locally, partition and persist outputs | Two replicas at startup; scalable |
| `reducer` | Consume reduce tasks, merge partial counts for a partition | Two replicas at startup |
| `tools` | Generate input, drive the coordinator and compare results | On-demand CLI |

### Execution lifecycle

1. `POST /jobs` creates a job document containing the input, reducer count and synthetic task delay.
2. `POST /jobs/{jid}/advance` publishes map tasks for missing map outputs. Each message contains a job ID and document index; workers read the input from MongoDB.
3. A mapper normalizes words, performs local combining, partitions the pairs and persists one logical output per document. It acknowledges the task after the database write.
4. Once all map outputs exist, a subsequent `advance` request publishes one reduce task per missing partition. Reducers fetch mapped outputs, select their assigned partition and sum counts by key.
5. The coordinator combines the disjoint reducer results after all reducer outputs exist. The demo CLI drives this lifecycle by polling and calling `advance`; job submission alone does not run the whole pipeline.

### Source code

| File | Responsibility |
| --- | --- |
| [`app/wordcount.py`](app/wordcount.py) | Sequential Word Count and reference result |
| [`app/model.py`](app/model.py) | Stable hash partitioning, map output and reduction |
| [`app/coordinator.py`](app/coordinator.py) | FastAPI job lifecycle and progress calculation |
| [`app/worker.py`](app/worker.py) | RabbitMQ consumers, output persistence and acknowledgments |
| [`app/infra.py`](app/infra.py) | MongoDB connection, durable queues and publisher confirms |
| [`app/demo.py`](app/demo.py) | Dataset generation, polling and assertions |
| [`docker-compose.yml`](docker-compose.yml) | Services and worker replication |

## Quick Demo (10–15 minutes)

From `distributed-mapreduce/`:

```bash
make demo
```

The command starts two mapper containers and two reducer containers, runs a job with 12 documents, scales the mapper service to four containers and repeats the same job. The expected result in both configurations is:

```json
{"big": 24, "cloud": 12, "data": 12, "orders": 12}
```

The output displays map/reduce progress, hostnames of mapper containers that completed tasks, the final result and elapsed seconds. Both runs assert equality with the sequential reference. Open the interfaces below to examine the corresponding job records. The walkthrough reproduces the experiment step by step and allows you to watch the queues while tasks execute.

## 1. Start the stack and inspect the workers

```bash
make up
make status
```

Open [RabbitMQ Management](http://localhost:15677) with username `lab` and password `lab`. In **Queues and Streams**, locate `map.tasks` and `reduce.tasks` after the workers initialize. Each queue is durable. Inspect the consumer count: two map consumers and two reduce consumers should connect when startup completes. The consumers use a prefetch count of one, limiting each worker to one unacknowledged message at a time.

Open [Mongo Express](http://localhost:8087), database `distributed`. Collections `jobs`, `maps` and `reduces` appear when documents are written. Open [Swagger UI](http://localhost:8008/docs) to see the job endpoints.

## 2. Preview the input and run a job

```bash
make seed COUNT=12
make run-job COUNT=12 DELAY=0.4
```

`make seed` previews the first three generated documents; it does not persist a separate input dataset. `make run-job` generates and submits the actual input. The following three patterns repeat four times:

```text
big data cloud orders
big data cloud orders big
big data cloud orders big big
```

The same `big` key occurs 24 times; the other three keys occur 12 times each. `DELAY` is an artificial sleep in each map task, in seconds, so concurrency is easier to observe. It is not representative of the cost of Word Count on real datasets.

While the command runs, refresh RabbitMQ's queue details. **Ready** messages are waiting for a worker, **Unacked** messages have been delivered but not yet acknowledged, and the consumer count shows the available workers. The map queue is populated first; reduce tasks are published only after the map barrier is satisfied. With the small dataset these transitions may be brief. To observe them for longer, run `make run-job COUNT=40 DELAY=1` in another terminal.

The CLI polls the job API and displays fields such as `mapped`, `map_total`, `reduced`, `reduce_total`, `mapper_workers`, `partition_occurrences` and `elapsed_seconds`. When `state` is `complete`, `result` contains the global counts. Copy the job ID to identify the run in Mongo Express or Swagger.

## 3. Inspect the intermediate results and partitions

Open the `distributed` database in Mongo Express. Locate the documents for the job ID returned in the terminal:

| Collection | Fields to inspect | Meaning |
| --- | --- | --- |
| `jobs` | `_id`, `documents`, `reducers`, `delay` | Input and execution configuration |
| `maps` | `job`, `index`, `worker`, `buckets` | One completed map task and its per-partition outputs |
| `reduces` | `job`, `index`, `worker`, `result` | One completed partition reduction |

A mapper applies a local combiner before partitioning. The partition function hashes each word deterministically with SHA-256 and computes the remainder modulo the number of reducers. For the first document, the expected `buckets` field is:

```json
[
  [["orders", 1]],
  [["big", 1], ["cloud", 1], ["data", 1]]
]
```

For this input and two partitions, `orders` always belongs to partition 0; `big`, `cloud` and `data` always belong to partition 1. The default 12-document run has `partition_occurrences: [12, 48]`, counting occurrences before local aggregation. Both reducer tasks have work, but the load is not necessarily balanced. Equal keys must reach the same partition for correct reduction.

The complete job has 12 logical map records and two logical reduce records. Reducer 0's output contains `orders: 12`; reducer 1 contains `big: 24`, `cloud: 12`, `data: 12`. Reducer index denotes a logical partition, not a particular container identity. The `worker` field identifies which container processed that task.

Use the terminal to retrieve the latest job:

```bash
make job-status
```

Or inspect any particular job with `GET /jobs/{jid}` in Swagger. The final result is `null` until all reduce partitions have completed.

## 4. Scale mapper workers and compare executions

```bash
make scale-mappers WORKERS=4
make status
make run-job COUNT=12 DELAY=0.4
make job-status
```

`make scale-mappers` starts additional mapper replicas without changing the number of logical tasks or reduce partitions. Verify that RabbitMQ reports four map consumers after they connect. Compare `mapper_workers` and elapsed time with the previous run. The same 12 documents produce the same result regardless of which worker executes each task.

The experiment illustrates concurrent scheduling rather than a throughput benchmark. Startup, queue delivery, MongoDB access, the two-second status polling interval and scheduling overhead affect elapsed time. The number of workers recorded may be lower than the number of configured containers if some workers receive no tasks. To make concurrency easier to see, repeat with a larger input and a higher delay.

## 5. Submit and follow a job from Swagger

In [Swagger UI](http://localhost:8008/docs), expand `POST /jobs`, select **Try it out**, and submit:

```json
{
  "documents": ["big data big", "data cloud", "orders cloud data"],
  "reducers": 2,
  "delay": 0.3
}
```

Copy the returned `job_id` and execute `POST /jobs/{jid}/advance` with it. Poll `GET /jobs/{jid}` until `mapped` reaches `3`. Execute `advance` again to schedule reducers, then poll until completion. The expected result is `big: 2`, `cloud: 2`, `data: 3`, `orders: 1`.

The CLI can also continue the most recently created job automatically:

```bash
docker compose run --rm tools python -m app.demo wait
```

This explicit scheduling shows the dependency between map and reduce phases. A production framework would normally provide its own autonomous scheduler and a distributed shuffle protocol.

## 6. Observe task retry and partition skew

### Worker failure

```bash
make demo-worker-failure
```

The command submits a 40-document job with a one-second map delay, stops the mapper containers abruptly, starts two mappers and waits for completion. In RabbitMQ, an unacknowledged message becomes eligible for redelivery when its consumer connection closes. Depending on timing, some tasks may not yet have been received when the workers stop.

Inspect `maps` in Mongo Express. Each logical output has a stable `_id` of the form `job_id:index`. The worker writes with `$setOnInsert` and acknowledges only after a successful write. Repeated deliveries therefore do not accumulate counts twice. Look for all 40 map outputs and two reduce outputs, with final counts `big: 79`, `cloud: 40`, `data: 40`, `orders: 40`; container hostnames may differ from the original workers. Inspect errors, if any, with `docker compose logs mapper reducer`. This experiment does not simulate failure of the coordinator, broker or database themselves.

### Data skew

```bash
make demo-data-skew COUNT=40
make job-status
```

The generated documents contain 30 occurrences of `big` and one of `data`. Both keys hash to partition 1 with two reducers. The expected output is `big: 1200`, `data: 40`; `partition_occurrences` is `[0, 1240]`. Local combining reduces the number of emitted records but does not change the count of occurrences assigned to each partition. Observe that a reducer can have an empty partition while another handles all keys. Partitioning by key ensures correctness but does not guarantee balanced work.

## Testing and cleanup

```bash
make test
make status
make logs
make down
```

The unit tests cover deterministic partitioning, aggregation and the reference dataset. `make run-job` and `make demo` perform integration assertions against the reference algorithm. If a job stalls, inspect the queues, container logs and `make job-status`; use the explicit `wait` command to resume the latest job. Unexpected processing errors are requeued, so repeated errors require inspecting the input and logs rather than resubmitting indefinitely.

`make down` stops the services but preserves MongoDB and RabbitMQ volumes. `make reset` deletes the lab's persisted jobs, results and queues. Do not run it if you want to retain experiment data.

This is a distributed execution example using multiple processes on a single Docker host. Intermediate data is stored in MongoDB rather than exchanged through a production network shuffle, and there is no data-local scheduling or high-availability cluster. The essential concepts are task distribution, phase coordination, partitioned reduction and retry-safe logical outputs.
