# Validation status — Spark 4.1 teaching baseline

## Checks actually completed during packaging

- 3 pure Python unit tests passed (generator determinism, exact totals and sizing validation).
- 13 Python files and 98 code cells in 11 notebooks parsed with `ast.parse`; all notebooks passed `nbformat.validate`.
- 14 XML configurations parsed, with no duplicate property names.
- 2 shell scripts passed `bash -n`.
- Compose YAML parsed; local checks for service dependencies, named volumes, bind mounts, build contexts and unique localhost port bindings passed (14 services). This is not `docker compose config`.
- 76 Makefile target dry runs passed (`make -n`). These do not launch services.
- Five slide links matched the included lab directory names and README anchors. All 55 slides and 16 SVG references were checked; 21 Python slide examples parsed.

## Integration verification still required

Docker Engine/Compose and PySpark were unavailable in the packaging environment; Maven artifact downloads were also blocked by network/DNS. No image build/pull, service startup, Docker network validation, actual SQL query, Spark job, Hive Metastore interoperability test, notebook execution against services, failure experiment or benchmark ran here. This is a statically checked teaching package, not an end-to-end certified deployment.

The versions are pinned teaching choices, not a fully locked dependency graph. Spark 4.1.0 documents Hive Metastore 4.1.0 compatibility; the runtime uses Maven-loaded Metastore client jars, requiring network access on first use. Hive's historical MapReduce mode, Hadoop 3.5.0 server/client interoperability, S3A against SeaweedFS and Iceberg JDBC catalog integration still need an actual run. The lab uses HadoopFileIO through S3A to avoid duplicate AWS SDK bundles; S3FileIO is an alternative recommended in the Iceberg AWS documentation. The new Compose project initializes new volumes; stop old stacks before starting this one because host ports overlap. Do not delete old volumes for migration.

## Local verification checklist

1. `make config`: validate Compose interpolation and profiles.
2. `make test`: run core unit tests in the built runtime.
3. `make smoke-all COUNT=2000`: sequential integration checks across Hive, shared Hive/Spark catalog, Spark with HDFS and S3, and Iceberg. This overwrites only designated lab outputs and stops the stack afterward on success.
4. From the Hive lab, `make up-shared`, `make seed COUNT=20000`, `make test-shared`, then use notebook 11 from a fresh kernel. The test asserts the exact expected count and delivered revenue through both engines and in both directions. Run it before using the demo in class.
5. Follow the individual README startup steps and execute each notebook with a fresh kernel. Check ARM emulation if necessary, Docker RAM/disk, ports, network and artifact access.

Local-only credentials, no TLS, disabled HDFS permission checks, no multi-host or NameNode HA. Never expose these classroom services publicly.
