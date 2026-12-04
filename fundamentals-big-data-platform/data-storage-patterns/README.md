# Data Storage Patterns — Lake, Warehouse and Marts

Part of [Chapter 7](../README.md). Local FTGO-inspired data demonstrates different storage purposes without introducing distributed storage or SQL engines reserved for Chapters 8–9.

## What this example demonstrates
Raw JSONL, schema-on-read, validation and deduplication, curated order facts, logical domain-specific marts, reproducible snapshot ETL. The local volume and PostgreSQL are **illustrations** of the patterns, not a production lake/warehouse.

## Quick Demo (10 minutes)

```bash
make demo
```

The command generates six FTGO order records plus three illustrative non-curated records, ingests the raw JSONL snapshot, runs ETL, then displays the warehouse rows and both mart views. No SQL or Python installation is required on the host.

| Stage | What to observe |
|---|---|
| Data Lake | Nine original records remain in JSONL, including nested fields and extra records. |
| Data Warehouse | Six curated order facts with a defined relational schema. |
| Data Marts | Sales grouped by day/restaurant and delivery metrics by restaurant. |

**Explain:** the same source data serves different purposes and users. The raw copy is preserved; curated tables and domain-oriented views make analysis easier. Optionally inspect `warehouse.orders`, `marts.sales`, and `marts.delivery` in Adminer. No detailed ETL recovery or quality framework discussion is required.

`make demo` deliberately replaces the lab's previous raw and curated snapshots. Use `make demo DEMO_COUNT=100` for a larger example. Finish with `make down`.

## Requirements and services
Docker Compose v2 and Make. Adminer <http://localhost:8088> (system PostgreSQL, server `postgres`, user/password `lab`, database `analytics`). `tools` runs on demand; raw and SQL volumes persist.

## Architecture
```mermaid
flowchart LR
 S[FTGO synthetic records] --> L[(Raw JSONL volume)]
 L --> E[Python ETL and validation]
 E --> W[(PostgreSQL curated order facts)]
 E --> Q[Quality report]
 W --> A[Sales mart view]
 W --> B[Delivery mart view]
```

## Project structure
`app/model.py` generates and transforms records; `app/main.py` runs ingestion/ETL/query commands; `sql/init.sql` defines the warehouse and mart views; `tests/` validates quality rules.

## Advanced Experiments (optional)
1. Generate 100 orders plus one malformed order, one duplicate, and one non-order log. `make ingest` copies the staged raw snapshot unchanged (replaces previous snapshot deliberately).
2. Inspect 103 raw records, with nested restaurant fields. Run ETL. Expect 100 accepted, one invalid, one duplicate, one non-order. Invalid/duplicate records remain in raw storage; the report explains exclusion.
3. In Adminer inspect `warehouse.orders`, `warehouse.quality`, `marts.sales`, `marts.delivery`. Sales groups by day/restaurant and sums integer cents; delivery averages minutes. Marts are views, not duplicate databases.
4. Run `make rebuild`; results are identical because ETL atomically replaces the curated snapshot. Generate a different count, ingest and rebuild to see the new snapshot.
5. Stop PostgreSQL and try ETL: the command fails without changing raw data. Restart and rerun. Malformed JSON syntax fails the entire ETL before writing; malformed record fields are counted as invalid.

## Limits
Small snapshot ETL in memory, no distributed compute, no catalog, no object storage, no incremental CDC, no production data quality framework. Detailed facts are denormalized for simplicity.

## Testing and clean up
`make test` executes pure deterministic tests in Docker. `make down` retains both volumes; `make reset` deletes them.

`make smoke` replaces the raw and curated snapshots with a known dataset and asserts quality/warehouse/mart counts.
