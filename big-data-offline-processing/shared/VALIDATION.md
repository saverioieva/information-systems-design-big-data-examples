# Validation status — Spark 4.1 teaching baseline

## Checks completed before the directory reorganization

- 3 pure Python unit tests passed (generator determinism, exact totals and sizing validation).
- 13 Python files and 98 code cells in 11 notebooks parsed with `ast.parse`; all notebooks passed `nbformat.validate`.
- 14 XML configurations parsed, with no duplicate property names.
- 2 shell scripts passed `bash -n`.
- Compose YAML parsed; local checks for service dependencies, named volumes, bind mounts, build contexts and unique localhost port bindings passed (14 services). This is not `docker compose config`.
- 76 Makefile target dry runs passed (`make -n`). These do not launch services.
- Five slide links matched the included lab directory names and README anchors. All 55 slides and 16 SVG references were checked; 21 Python slide examples parsed.

## Reorganization checks

- Three pure Python unit tests passed again.
- All 11 notebooks validated and code cells parsed; all 11 headless notebook paths checked with Make dry runs.
- Python sources parsed; local README links, Compose bind mounts and build contexts checked.
- Docker and Marp rendering were not run after reorganization.

## Integration verification still required

Docker Engine/Compose and PySpark were unavailable in the packaging environment; Maven artifact downloads were also blocked by network/DNS. No image build/pull, service startup, Docker network validation, actual SQL query, Spark job, Hive Metastore interoperability test, notebook execution against services, failure experiment or benchmark ran here. This is a statically checked teaching package, not an end-to-end certified deployment.

The versions are pinned teaching choices, not a fully locked dependency graph. Spark 4.1.0 documents Hive Metastore 4.1.0 compatibility; the runtime uses Maven-loaded Metastore client jars, requiring network access on first use. Hive's historical MapReduce mode, Hadoop 3.5.0 server/client interoperability, S3A against SeaweedFS and Iceberg JDBC catalog integration still need an actual run. The lab uses HadoopFileIO through S3A to avoid duplicate AWS SDK bundles; S3FileIO is an alternative recommended in the Iceberg AWS documentation. The new Compose project initializes new volumes; stop old stacks before starting this one because host ports overlap. Do not delete old volumes for migration.

## Local verification checklist

Run shared targets from `shared/`.

1. `make config`: validate Compose interpolation and profiles.
2. `make test`: run core unit tests in the built runtime.
3. `make smoke-all COUNT=2000`: sequential integration checks across Hive, shared Hive/Spark catalog, Spark with HDFS and S3, and Iceberg. This overwrites only designated lab outputs and stops the stack afterward on success.
4. From the shared catalog lab, `make up`, `make seed COUNT=20000`, `make test`, then use notebook 09 from a fresh kernel. The test asserts the exact expected count and delivered revenue through both engines and in both directions. Run it before using the demo in class.
5. Follow the individual README startup steps and execute each notebook with a fresh kernel. Check ARM emulation if necessary, Docker RAM/disk, ports, network and artifact access.

Local-only credentials, no TLS, disabled HDFS permission checks, no multi-host or NameNode HA. Never expose these classroom services publicly.

## Runtime compatibility notes

Pinned teaching baseline: Spark/PySpark **4.1.0** (not the newest patch release), Java 17, Python 3.11, Hive and Hive Metastore **4.1.0**, Hadoop client **3.4.2**, Hadoop servers **3.5.0** (Java 17 server runtime), AWS SDK v2 **2.29.52** matching Hadoop 3.4.2, Iceberg **1.12.0** with the Spark 4.1 runtime, SeaweedFS 4.47 and PostgreSQL 16.6. Spark 4.1 defaults to ANSI SQL behavior; explicit schemas are used. Hadoop 3.5.0 is selected because Hive 4.1 needs Java 17 for its distributed task code; the official Hadoop 3.4.3 image used Java 11, while Hadoop 3.5.0 formally supports Java 17 on the server. MapReduce is selected for the historical Hive execution demo, not as the recommended modern engine. Spark is not an internal Hive 4 execution engine. The shared Hive Metastore experiment uses supported client version configuration and simple external Parquet tables. S3A uses the file committer for the local S3-compatible lab; no production committer guarantees are implied. Iceberg reuses the S3A client through HadoopFileIO, avoiding a second AWS SDK bundle in the shared runtime. S3FileIO is an alternative recommended by Iceberg for production S3 workloads. The runtime downloads required libraries; dependency resolution and real integration must be tested with Docker.
