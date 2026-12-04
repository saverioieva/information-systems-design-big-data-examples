# Stream Processing Fundamentals — Event Time, Windows and State

Part of [Chapter 7](../README.md). Reuses the Kafka KRaft configuration style from Chapter 5; focuses on processing rather than broker fundamentals.

## What this example demonstrates
Tumbling 10-second windows, sliding 10-second windows with 5-second step, count windows of 3 accepted events, event-time vs processing-time, late events, durable aggregation and deduplication. No Flink or Spark.

## Quick Demo (10–15 minutes)

```bash
make demo
```

The command starts Kafka, the Python stream processor and its state store, then publishes two waves of four events. It waits for the real processor to consume each wave and prints tumbling, sliding and count-window results before sending the next wave. A new run ID is generated every time; no reset is required.

**Explain:** with stream processing, results become available as data arrives; batch processing aggregates after input is available. Tumbling windows do not overlap; sliding windows can share events; count windows are based on the number of accepted events. The final batch comparison recomputes a single aggregate over the accepted events and checks it against the sum of disjoint tumbling windows (including provisional windows). This is a semantic comparison, not a latency benchmark.

| Wave | What to observe |
|---|---|
| First 4 events | Partial results already available; an out-of-order event is accepted. |
| All 8 events | Seven accepted, one late event excluded; first tumbling window has three orders and 5500 cents. |

No detailed explanation of watermarks, offset commits or transactional state is needed in class. The demo prints the run ID for further inspection. Finish with `make down`.

## Requirements and services
Docker Compose v2 and Make. Kafbat UI <http://localhost:8089>, Swagger <http://localhost:8009/docs>. Single partition and one consumer deliberately simplify event-time progression. Local-only Kafka, no authentication.

## Architecture
```mermaid
flowchart LR
 P[FTGO producer] --> K[Kafka orders.events]
 K --> W[Python stateful processor]
 W --> DB[(PostgreSQL events and windows)]
 DB --> API[FastAPI inspection]
 W -. commit offset after DB transaction .-> K
```

## Project structure
`app/model.py` window functions and deterministic trace; `store.py` transaction and deduplication; `processor.py` Kafka adapter; `demo.py` producer and inspector; `api.py` read API; `sql/init.sql` state schema.

## Advanced Experiments (optional)
1. Produce 8 events with logical event times (seconds relative to a fictional start): 1,3,12,9,22,2,25,32. Inspect until 8 unique events appear. Event at 9 is out of order but accepted; at 2 it is late and excluded. Expect 7 accepted and max event time 32, watermark 27.
2. A global watermark per run is `max_seen_event_time - 5`. Events older than it are dropped; equality is accepted. A time window is closed once its exclusive end is at or below the watermark. Results for unclosed windows are provisional; no clock-driven watermark advancement. Count windows are indexed by accepted arrival sequence (end exclusive), final after 3 events. Sliding windows start at nonnegative multiples of 5.
3. Compare `tumbling` and `sliding` windows. The first tumbling window has 3 orders and 5500 cents, triggering the 4000-cent illustrative alert. Inspect processing timestamps vs logical event time (different reference systems).
4. Replay the same RUN: event IDs repeat; state must remain unchanged. The processor commits Kafka offset only after the PostgreSQL transaction; a retry after commit is deduplicated by `(run_id,event_id)`. Restart and repeat; state persists. Use a new `RUN=trial2` for an independent experiment.
5. Stop the processor, produce a new run, inspect Kafka lag, then `docker compose start processor` and inspect results. Kafka retains events while the processor is offline.

## Limits
One partition, a synthetic logical clock, fixed windows, one global watermark per run, no distributed state or real event-time synchronization. Alert is a flag in the inspection response, not an external notification. Invalid Kafka payloads stop processing (inspect logs/reset); no dead-letter policy. State grows without retention in this small demo. No claim of end-to-end exactly-once for external side effects.

## Testing and clean up
`make test` runs pure tests in Docker. `make down` retains Kafka and PostgreSQL volumes; `make reset` deletes both.

`make smoke` publishes a fresh deterministic run and waits for expected persisted window counts.
