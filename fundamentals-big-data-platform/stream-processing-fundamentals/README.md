# Stream Processing Fundamentals — Event Time, Windows and State

Run commands from this lab directory unless otherwise indicated.

This standalone lab accompanies [Chapter 7 — Big Data Platforms: Fundamentals and Architecture](../README.md). It processes synthetic order events from Kafka and incrementally maintains order counts and revenue in PostgreSQL. A FastAPI endpoint exposes the accepted events, event-time progress and window state. The same accepted input is also aggregated as a bounded batch for comparison.

## Learning goals

- Distinguish bounded batch aggregation from incremental stream processing.
- Compare event time with processing time.
- Observe tumbling, sliding and count-based windows.
- Understand how a watermark and a late-event policy affect window results.
- Inspect durable aggregation state and deduplication during event replay.

## Architecture

```mermaid
flowchart LR
    P[Python producer / demo CLI] -->|Order events| K[(Kafka / orders.events)]
    K -->|Consume in partition order| W[Python stream processor]
    W -->|Atomic event and window updates| DB[(PostgreSQL)]
    W -. Commit offset after DB transaction .-> K
    DB --> API[FastAPI inspection API]
    U[Browser / Swagger] --> API
    KU[Kafbat UI] --> K
    DB -->|Read snapshot| B[CLI batch comparison]
```

Kafka stores the event stream; it does not calculate the windows. The processor subscribes to `orders.events` as consumer group `window-processor`, applies the window assignment and late-event policy, and persists the event record and aggregate changes in a database transaction. Kafka offsets are committed after the database operation succeeds. FastAPI reads the resulting state; it does not consume events or calculate aggregations.

| Component | Role | Access |
| --- | --- | --- |
| `kafka` | Kafka broker in KRaft mode | Internal `kafka:19092`; host `localhost:29097` |
| `topics` | One-shot creation of `orders.events` with one partition | Compose initialization service |
| `kafka-ui` | Inspect topic messages, offsets and consumer groups | [Kafbat UI](http://localhost:8089) |
| `processor` | Consumer, late-event policy and incremental aggregates | `docker compose logs processor` |
| `postgres` | Persistent runs, events and window state | Internal `postgres:5432` |
| `api` | Read-only view of processing state for a run | [Swagger UI](http://localhost:8009/docs) |
| `tools` | Producer, inspection CLI and demo assertions | On-demand CLI |

The broker uses the same single-node KRaft configuration as [Distributed MapReduce](../distributed-mapreduce/README.md#kafka-concepts-used-in-this-lab), but here the input is a continuous event stream rather than a bounded batch.

All events for a run are keyed by `run_id`. The topic has one partition, so the example can distinguish producer arrival order from event-time order without cross-partition coordination. Each run has its own event identifiers, maximum event time and aggregate state.

### Source code

| File | Responsibility |
| --- | --- |
| [`app/model.py`](app/model.py) | Window assignment, late-event predicate, trace and batch comparison |
| [`app/processor.py`](app/processor.py) | Kafka consumer loop and offset commits |
| [`app/store.py`](app/store.py) | Transactional state updates, deduplication and state inspection |
| [`app/api.py`](app/api.py) | `GET /runs/{run_id}` inspection endpoint |
| [`app/demo.py`](app/demo.py) | Event producer, two-wave demo, inspection and assertions |
| [`sql/init.sql`](sql/init.sql) | Tables `runs`, `events` and `windows` |
| [`tests/test_model.py`](tests/test_model.py) | Windowing, lateness and aggregation tests |

## Quick Demo (10–15 minutes)

From `stream-processing-fundamentals/`:

```bash
make demo
```

The command starts the stack and creates a new run ID. It publishes the first four events, waits until the processor has persisted them, displays the current windows, then publishes four more events and displays the updated windows. Finally it compares a batch aggregate over the accepted events with the sum of disjoint tumbling windows. Expected final result: **8 received events, 7 accepted events, 1 late event and 14000 cents of accepted revenue**. Copy the `Run ID` printed at the start to inspect the run in Swagger or from the CLI.

The following walkthrough explains what to inspect before, during and after this demonstration.

## 1. Start the stack and open the interfaces

```bash
make up
make status
```

Open [Kafbat UI](http://localhost:8089). Select the `stream-fundamentals` cluster, then **Topics**, then `orders.events`. The topic has one partition. Open its messages view to inspect event keys, JSON values and offsets after publishing. In **Consumer Groups**, inspect `window-processor` and its lag. Menu labels may vary slightly by UI version.

Open [Swagger UI](http://localhost:8009/docs) in a second tab. The `GET /runs/{run_id}` endpoint returns the state associated with a specific run. Before any events for that ID are processed it returns `status: no events yet`.

To observe the consumer as messages arrive, open a second terminal in this directory:

```bash
docker compose logs -f --tail=0 processor
```

The processor logs each event identifier and its classification: `accepted`, `late` or `duplicate`. Stop following the logs with Ctrl+C; the processor remains running.

## 2. Understand the event trace and time model

The event structure is:

```json
{"run_id": "example", "event_id": "E0", "event_ts": 1, "amount_cents": 1200}
```

`event_ts` is a synthetic event-time value in seconds relative to the beginning of the example, not a wall-clock timestamp. The database records a real `processing_ts` when the event is processed. `amount_cents` is an integer measure used for revenue aggregation.

Events are published in the following order:

| Event | Event time (s) | Revenue (cents) | Final classification |
| --- | ---: | ---: | --- |
| E0 | 1 | 1200 | Accepted |
| E1 | 3 | 1800 | Accepted |
| E2 | 12 | 1000 | Accepted |
| E3 | 9 | 2500 | Accepted, out of order |
| E4 | 22 | 2000 | Accepted |
| E5 | 2 | 9999 | Late, excluded from aggregates |
| E6 | 25 | 3500 | Accepted |
| E7 | 32 | 2000 | Accepted |

Event E3 arrives after E2 even though its event time is earlier. Kafka preserves the sequence in the partition; it does not reorder messages according to the application's `event_ts` field. The processor determines which events are admissible using event-time progress.

## 3. Observe incremental processing in two waves

With the stack running, execute the demonstration without restarting services:

```bash
docker compose run --rm tools python -m app.demo demo
```

The first wave contains E0–E3. Before the second wave is published, the processor has already produced partial aggregate results: four accepted orders, 6500 cents, and a maximum event time of 12 seconds. The demo prints all existing windows and indicates whether each is closed or provisional.

For example, after the first wave:

| Tumbling window | Orders | Revenue (cents) | Status |
| --- | ---: | ---: | --- |
| [0, 10) | 3 | 5500 | Provisional |
| [10, 20) | 1 | 1000 | Provisional |

The second wave contains E4–E7. E5 arrives too late under the configured policy, but the other events update the aggregates. Note the change in the window state and the processing log. The input is published in two batches only to make the incremental results observable; the consumer processes each individual Kafka record.

Inspect the completed run using its printed ID (replace the example ID):

```bash
make inspect RUN=demo-REPLACE_WITH_PRINTED_ID
```

The terminal groups the JSON response by field, keeping each event and window record on a single line when it fits. Long records wrap without dropping fields. In Swagger, expand `GET /runs/{run_id}`, click **Try it out**, enter that same ID and execute. Inspect:

| Response field | Meaning |
| --- | --- |
| `run.max_ts` | Greatest accepted event time |
| `run.accepted` | Number of unique accepted events |
| `watermark` | Event-time threshold for late events |
| `events` | Unique events, event time, processing timestamp and `late` flag |
| `windows` | Window type, boundaries, order count, revenue and closure state |

The final values are `max_ts = 32`, `accepted = 7` and `watermark = 27`. Eight unique events are retained, including E5 with `late: true`.

## 4. Compare windowing strategies

The processor assigns each accepted event to all applicable windows. Time intervals are half-open: `[start, end)` includes the start but excludes the end. Count windows use one-based accepted-arrival sequence numbers rather than timestamps.

### Tumbling time windows

Each event belongs to one non-overlapping 10-second interval. The final state is:

| Interval (s) | Orders | Revenue (cents) | Status |
| --- | ---: | ---: | --- |
| [0, 10) | 3 | 5500 | Closed |
| [10, 20) | 1 | 1000 | Closed |
| [20, 30) | 2 | 5500 | Provisional |
| [30, 40) | 1 | 2000 | Provisional |

The sum across these disjoint windows is seven orders and 14000 cents. The first interval has `alert: true` because its revenue is at least 4000 cents. This is an inspection flag, not an external notification.

### Sliding time windows

A window is 10 seconds long and starts every 5 seconds. An event can contribute to two overlapping windows. E2, at time 12, contributes to `[5, 15)` and `[10, 20)`. E0, at time 1, contributes only to `[0, 10)` because windows start at nonnegative times.

| Interval (s) | Orders | Revenue (cents) | Status |
| --- | ---: | ---: | --- |
| [0, 10) | 3 | 5500 | Closed |
| [5, 15) | 2 | 3500 | Closed |
| [10, 20) | 1 | 1000 | Closed |
| [15, 25) | 1 | 2000 | Closed |
| [20, 30) | 2 | 5500 | Provisional |
| [25, 35) | 2 | 5500 | Provisional |
| [30, 40) | 1 | 2000 | Provisional |

Do not sum overlapping sliding windows to compute global revenue: the same accepted event can appear in more than one window.

### Count windows

Every three accepted events in arrival order form a non-overlapping count window. Late events do not increment the accepted sequence counter.

| Accepted sequence | Orders | Revenue (cents) | Status |
| --- | ---: | ---: | --- |
| [1, 4) | 3 | 4000 | Closed |
| [4, 7) | 3 | 8000 | Closed |
| [7, 10) | 1 | 2000 | Provisional |

Count windows close after three accepted records; their closure does not depend on the event-time watermark.

## 5. Understand watermarks and late events

This lab uses a five-second tolerance. For each run, the watermark is `maximum accepted event time - 5`. An event with a timestamp strictly below the current watermark is stored with `late: true` and excluded from window updates. Equality with the watermark is accepted.

- When E3 arrives, the maximum time is 12 and the watermark is 7. Its timestamp 9 is accepted, even though it is out of order.
- When E5 arrives, the maximum time is 22 and the watermark is 17. Its timestamp 2 is below the watermark and it is rejected from the aggregates.
- After E7, the watermark reaches 27. Time windows ending at or before 27 are closed; later windows remain provisional.

The processor advances event time only as accepted events arrive; waiting in real time does not close the final windows. The watermark is a simplified per-run policy, not a general distributed watermark implementation.

## 6. Compare batch and stream aggregation

At the end of `make demo`, the CLI reads the persisted events, filters out late events, computes their total count and revenue as a bounded batch, and compares that with the sum of the incremental tumbling window aggregates (including provisional windows).

Expected lines:

```text
Batch result: 7 orders, 14000 cents
Stream result (including provisional windows): 7 orders, 14000 cents
PASS: incremental windows agree with the batch aggregate for accepted events.
```

Both calculations use the same seven accepted events. A batch that included all eight unique events would instead count eight orders and 23999 cents; the difference comes from the late-event policy, not the batch or stream model itself. The comparison illustrates semantic equivalence for a common input, not a performance benchmark.

## 7. Publish, replay and inspect persistent state

For an independent manual run, choose a new run ID:

```bash
make produce RUN=trial1
make inspect RUN=trial1
```

`produce` publishes all eight events without waiting for processing. Repeat `make inspect` until eight events are present, or inspect the run in Swagger. The results should match the final state above. You can also view the SQL state directly using the PostgreSQL client inside its container:

```bash
docker compose exec postgres psql -U lab -d streams -c "SELECT * FROM runs WHERE run_id='trial1';"
docker compose exec postgres psql -U lab -d streams -c "SELECT event_id,event_ts,late FROM events WHERE run_id='trial1' ORDER BY event_id;"
docker compose exec postgres psql -U lab -d streams -c "SELECT kind,start_at,end_at,orders,revenue_cents FROM windows WHERE run_id='trial1' ORDER BY kind,start_at;"
```

Replay the same input:

```bash
make replay RUN=trial1
```

Wait for the consumer lag to return to zero in Kafbat UI, then inspect the run again. Kafka contains additional messages, but the database still contains eight unique events and the window totals are unchanged. The primary key `(run_id, event_id)` and the transactional existence check prevent repeated events from updating counts again. Inspect `duplicate` classifications in the processor logs.

To explore a temporary consumer outage:

```bash
docker compose stop processor
make produce RUN=trial2
make inspect RUN=trial2
```

The events are retained in Kafka while the processor is stopped. The new run has no persisted state yet; consumer lag can increase. Restart the consumer:

```bash
docker compose start processor
make inspect RUN=trial2
```

Repeat inspection until all events appear. The same window results are reconstructed incrementally from the queued messages. `make restart-processor` is also available for restarting the running consumer. Kafka offsets and database state persist in separate volumes. This example demonstrates deduplication for the transactional state updates, not a general exactly-once guarantee for external side effects.

## Testing and cleanup

```bash
make test
make smoke     # starts a fresh test run on the running stack
make logs
make down
```

The unit tests cover window assignment, lateness and batch/stream agreement. The smoke test publishes a fresh trace and checks persisted results. If a run does not complete, inspect `docker compose logs processor`, topic creation and consumer group lag. A malformed message can stop the processor; this lab does not implement a dead-letter topic. `make down` preserves Kafka and PostgreSQL state. `make reset` deletes both volumes, including events, offsets and aggregates.

The lab intentionally uses a single Kafka partition, one processor and fixed window rules. Persistent state and event history are retained for inspection; no automatic state retention or distributed recovery protocol is configured.

See [chapter validation notes](../VALIDATION.md) for completed static/unit checks and integration checks still required on a Docker host.
