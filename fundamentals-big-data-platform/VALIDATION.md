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
