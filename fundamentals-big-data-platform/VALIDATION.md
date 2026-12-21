# Validation status — Chapter 7

## Persistent MapReduce benchmark update

- All 25 first-lab unit tests passed (18 existing and 7 new). The new tests use an in-memory collection double, real local spawned processes, and intentionally altered persisted outputs to verify that each stage actually reads the preceding stage from storage. They cover chunk boundaries, both combiner modes, result equivalence, repeated runs, failure status, input size checks and CLI benchmark reporting.
- New commands: `make benchmark-persistent`, `make benchmark-compare`, and `make benchmark-persistent-smoke`. The new benchmark uses a separate `lab_benchmark` database and does not change `lab`.
- A live MongoDB integration check and measured persistent timings are still required on a Docker host. Run `make benchmark-persistent-smoke` in `mapreduce-fundamentals/`, followed by `make benchmark-compare DOCUMENTS=32 WORDS=10000`. No storage speedup figures are claimed in this package.

## Checks completed for the previous combined Chapters 7–8 package

- 62 pure Python unit tests passed: 18 local MapReduce, 13 distributed MapReduce, 16 storage patterns, 6 stream processing, 9 shared utilities.
- The new compute tests use an in-memory object-store test double and exercise the real aggregation against the deterministic 20,000-order dataset, repeatability, missing input, tampered reports and small datasets. They do not use a running object store. The job receives no local dataset directory.
- All 53 Python files and 10 Python code cells across 3 notebooks parsed successfully; notebooks passed nbformat validation.
- All 5 Compose YAML files and 4 XML configuration files parsed. Service dependencies, bind mount sources, named volume references and build contexts were checked locally. 125 Makefile target dry runs completed.
- No Spark services, imports, packages or references remain in Chapter 7. The Python compute service mounts only the read-only utility scripts. JupyterLab is retained as a separate client for seeding and inspecting storage.
- The official Apache Hadoop 3.5.0 image tag and Java 17 server requirement were checked against [Apache Hadoop documentation](https://hadoop.apache.org/docs/r3.5.0/) and [Docker Hub](https://hub.docker.com/r/apache/hadoop/tags).

## Checks still required on a Docker host

Docker Engine/Compose is not installed in the packaging environment. Image pulls/builds, actual HDFS/YARN jobs, S3 requests against SeaweedFS, integration tests against Kafka and databases, container lifecycle and notebook execution against services were not tested. Static YAML checks are not equivalent to `docker compose config`. The complete test suite for Chapter 8 is described separately in its `VALIDATION.md`.

1. Stop older stacks with their original Makefiles before replacing the folders. Ports overlap between chapters; run `make stop-all` here before starting Chapter 8.
2. Run `make config`, `make test` and `make smoke-all COUNT=2000` from this chapter directory on a Docker host. Use the individual lab READMEs for additional integration checks.
3. Run `make demo` from `decoupled-storage-compute`, then `make verify-report` while compute is stopped. Recreate compute and run the same job without reseeding, then compare the persisted report.
4. Open JupyterLab and run the storage/compute notebook with compute stopped.

The Hadoop 3.5.0 services use fresh HDFS volume names ending in `_35`; regenerate the synthetic data instead of treating this as an in-place HDFS upgrade. The original object-store volume name is retained. Old objects from previous exercises may still be listed; the new report uses a fixed CSV key and the notebook reads that key only. Do not delete volumes merely to upgrade the code. The Hadoop image is amd64; ARM hosts may need emulation. All service credentials are local teaching credentials.

## HDFS Fundamentals extension

The existing Hadoop lab now supports an HDFS-only startup and a separate YARN/MapReduce learning path. The new shell scripts passed Bash syntax checks; the deterministic payload was generated locally and its exact length (3,407,872 bytes) and four distinct block-boundary markers were verified. The new lab targets and documented Make invocations were checked in dry-run; the HDFS CLI commands were reviewed against the Apache Hadoop 3.5.0 File System Shell and HDFS Commands Guide. No Compose, HDFS configuration or named volume changes were needed.

Live verification remains required on a Docker host: from `hadoop-yarn-cluster/`, run `make hdfs-demo`, then `make hdfs-fail`, `make hdfs-report`, `make hdfs-inspect`, `make hdfs-verify` and `make hdfs-recover`. Observe the actual block count and replica locations and confirm successful reads with one DataNode stopped. The fault experiment is optional and is intentionally not part of `make smoke-all`; that command now runs the non-failure HDFS sequence before starting YARN. Run `make yarn-up`, `make seed COUNT=2000` and `make test` afterward to verify the transition to the full execution stack. Docker is not installed here, so no live HDFS, YARN or failure-recovery results are claimed.


## Native OLAP and optional Superset extension

- 21 storage lab unit tests passed (16 previous, 5 new). The new tests exercise the independent six-order Python cube reference (35 rows, 8 masks, 7,500 cents and 6 orders per grouping level), unordered cross-engine comparison, subtotal key normalization and mismatch detection using mocked query results. They do not execute SQL on PostgreSQL or ClickHouse.
- The Superset import bundle passed one offline structural test: ZIP integrity, valid UUIDs, database/dataset/chart references, four chart positions, dashboard slug, and the intended read-only database configuration. Both SVG figures were rendered and visually inspected. Compose YAML parsing, Python syntax, Bash syntax and dry runs of all new Make targets passed.
- Native CUBE/ROLLUP/GROUPING semantics and the Superset 6.0 import fields were reviewed against the official documentation and tagged Superset source. ClickHouse subtotal defaults are normalized by mask on the client to avoid interactions between GROUPING and group_by_use_nulls=1. The dashboard uses the official 6.0.0-dev image and PostgreSQL only. No Superset container, dashboard rendering or real database OLAP execution was available in this environment.
- On a Docker host, from data-storage-patterns/, run `make demo`, `make olap-compare`, `make smoke`, then (optional) `make superset-up` and `make superset-smoke`. Open http://localhost:8089/superset/dashboard/ftgo-analytics/ to confirm all four charts render without errors and reflect the loaded snapshot. The Superset smoke checks metadata and the read-only warehouse connection, not frontend chart rendering. `make down` includes the BI profile; `make reset` deletes the lab's BI metadata as well as the warehouse and lake volumes.

### Larger OLAP teaching snapshot

The compact six-order walkthrough remains unchanged. `make olap-prepare` now defaults to 20,000 orders using a separate deterministic profile: 90 dates, 12 restaurants, 3 cuisines, 1,000 customers and 2 segments. The reference transformation produces 20,003 raw records, 20,000 facts, 25,999,700 revenue cents, 1,080 daily restaurant groups and 1,092 cube rows (540 detail groups). The added test checks these counts, deterministic regeneration and reconciliation of all eight grouping masks. All 22 storage tests and the offline dashboard bundle test passed. The table chart row limit is 5,000; the schematic preview is generated from the Python reference dataset. Make dry runs passed for the new preparation target and optional BI targets. No live database or Superset rendering test was performed. On Docker, use `make up`, `make olap-prepare`, `make olap-compare`, `make superset-up`, `make superset-smoke`; open the dashboard to confirm all four charts render. Run `make smoke` before the larger preparation if desired, because smoke replaces the snapshot with 100 orders.

## Superset warehouse exploration and mart reporting update

- The existing 20,000-order generator, native OLAP SQL, ETL, physical schema and Compose infrastructure were preserved. Superset now has two dashboards, three registered views, ten charts, five dashboard filters and two saved queries. The delivery charts are excluded from the sales day filter.
- All 22 storage tests and four offline Superset bundle tests passed. Bundle tests cover reference integrity, chart field names, mart aggregation semantics, filter scope and authorized saved query source. Both schematic SVG previews were generated from the reference data, rendered and visually inspected. Make dry runs and Bash syntax checks passed.
- Reviewed Superset 6.0.0 tagged source for dashboard imports, native filter UUID mapping, pivot controls and the SavedQuery model. The inherited 6.0.0-dev container image was not run here. On a Docker host, run the sequence in the lab README, then open both dashboards and test slice, dice, pivot, the sales-only date filter and the saved SQL queries. The new smoke test is prepared for this live check, but has not been executed against Superset or PostgreSQL.

## Direct dimensional access and view comparison

- The original four star tables, ETL, 20,000-order generator, native OLAP files, marts, and two dashboard definitions are preserved. The ordinary `warehouse.orders` view now joins `dim_date` as well and appends `year`, `month`, and `day_of_month`. `make up` refreshes the view definitions in both warehouses, including existing volumes. The BI account has SELECT on the three views and four dimensional tables; no new write grants. The two dashboards retain three registered datasets and ten charts; six saved SQL Lab queries compare direct joins and the view, including CUBE and ROLLUP.
- 25 storage unit tests and five offline Superset bundle tests passed. New relational tests execute the portable SELECT queries and the order-view definition (using SQLite CREATE VIEW syntax) over all 20,000 generated facts and verify them against an independent Python grouping: 18 monthly/cuisine/segment groups, 20,000 distinct orders, 25,999,700 cents. This is a SQLite test of relational equivalence, not a PostgreSQL or ClickHouse integration test. The EXPLAIN dispatch is mocked in unit tests. Python syntax, Compose YAML, local lab README references and Make dry runs passed.
- PostgreSQL 16 CREATE VIEW and view-rewriting documentation was checked. On a Docker host, use `make up`, `make olap-prepare` (only if replacing the snapshot is intended), `make star-access-compare`, `make star-access-explain`, `make superset-up`, `make superset-smoke`. The smoke script checks permissions, date dimension consistency, all six saved queries and equivalence of the three query pairs in real PostgreSQL. Actual PostgreSQL/ClickHouse execution, EXPLAIN output, migration on existing volumes and Superset import/rendering are not verified here. No performance conclusions are inferred from the plans. Export custom dashboard changes before reimporting.

## Automatic BI startup and end-to-end demo

- `make up` now initializes the core services and BI without replacing the snapshot. `make up-core` is the SQL-only startup path; `make demo-small` retains the compact walkthrough. `make demo` loads the deterministic OLAP snapshot (20,000 orders by default), reconciles both warehouses, runs OLAP and star/view comparisons, initializes Superset and runs its integration smoke check. This intentionally replaces the synthetic snapshot, not the volumes.
- The BI initializer generates the dashboard ZIP in a temporary writable directory, independent of the read-only source mount or a checked-in binary. Offline bundle tests exercise the same generator CLI and do not require a prebuilt archive. The default startup reimports the packaged dashboard definitions; export any custom edits first.
- Five offline bundle tests, shell syntax and Make dry runs passed. Real Docker startup, database queries, Superset import, browser rendering and filter interactions still require verification on a Docker host. From the storage lab, run `make demo`, then open both dashboard URLs printed by the target. On a populated warehouse, `make up` followed by `make superset-smoke` checks the existing snapshot without regenerating it.

## Hadoop FTGO teaching path

Three new local streaming tests passed, including a 20,000-order generator run with mapper, local combine and reducer subprocesses compared against an independent CSV aggregation. Three existing generator/sizing tests also passed. Five new notebooks passed nbformat and Python syntax validation; Compose YAML, HDFS XML and selected Make dry runs passed. Docker was unavailable: worker image build, Hadoop Streaming submission, WebHDFS redirects, live notebook execution and JobHistory REST counters remain to be tested on a Docker host. Run the new Hadoop lab README sequence and `make test` before classroom use.
