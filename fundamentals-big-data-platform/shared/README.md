# Shared Infrastructure

Common resources for [Hadoop Cluster and YARN](../hadoop-yarn-cluster/README.md), [S3-Compatible Object Storage](../object-storage-fundamentals/README.md) and [Decoupled Storage and Compute](../decoupled-storage-compute/README.md). This directory is not a separate lab.

| Resource | Purpose |
| --- | --- |
| `docker-compose.yml` | Shared Hadoop, SeaweedFS, Python compute and JupyterLab services, profiles and named volumes. |
| `conf/` | Hadoop configuration files. |
| `runtime/` | Shared Python runtime image (JupyterLab, Boto3, Pandas). |
| `scripts/` | Dataset generation, HDFS exercises and DataNode readiness, capacity planning, storage and compute utilities. |
| `notebooks/` | Interactive lab notebooks. |
| `datasets/` | Generated local data (not tracked by Git). |
| `tests/` | Unit tests for shared utilities. |

Use the [chapter Makefile](../Makefile) or the individual lab Makefiles to start services, run exercises and stop the stack. For direct Compose commands from the chapter directory, use `docker compose -f shared/docker-compose.yml` with the appropriate profile. The Compose project name and S3 volume are unchanged; new HDFS volume names end in `_35`. The compute container mounts only the utility source code read-only and obtains all input from S3. JupyterLab uses a persistent Docker workspace at `/workspace`, preserving notebook, dataset and Python module paths.

See the [Chapter 7 guide](../README.md) for the execution order and [validation notes](../VALIDATION.md) for checks still required. From the chapter directory, `make down` preserves the named volumes; `make reset` deletes the shared volumes.


### JupyterLab workspace

Original notebooks are mounted read-only outside the Jupyter root. At startup,
missing notebooks are copied into the `notebook_workspace` Docker volume.
Existing copies are never overwritten, including after a Git pull or restart.
Delete an individual working copy and restart Jupyter to restore that notebook
from the current original. `docker compose down` preserves the workspace;
`down -v` (including the existing `make reset` target) deletes it along with
other project volumes. Export any work you want to keep before resetting.
Scripts and configuration remain read-only; generated datasets retain their
existing shared writable bind mount for HDFS ingestion. Notebook edits and
outputs do not modify the Git-tracked originals.

## Startup diagnostics and regression checks

- Run `make doctor` from a lab to inspect the shared stack without starting or deleting services. Optional stopped services are expected; inspect the reported status and health.
- ResourceManager startup waits for hostname resolution and its RPC port before workers start. HistoryServer checks its Docker service address; its bind host remains `0.0.0.0`.
- If ResourceManager exits with `UnknownHostException`, recreate only that service from the shared Compose directory: `ENABLE_YARN=true docker compose --profile hadoop up -d --force-recreate --no-deps resourcemanager`. Then retry the lab's `make up`.
- Run the existing `make smoke-all` from the module root on a dedicated teaching stack. It runs real jobs and stops services at the end; it is not a read-only diagnostic. Repeat after a normal shutdown to check reuse of existing volumes.
- `down` preserves named volumes; `reset` deletes them, including notebook workspaces. Do not reset to fix a DNS or health-check failure.
- Notebook originals are read-only; existing working copies are intentionally preserved across restarts. To test isolation, edit a working copy in JupyterLab, restart it, and verify both persistence and an unchanged original with `git diff -- '*.ipynb'`.
- S3A compatibility must be verified by running the relevant Hive/Spark smoke tests, not merely by validating Compose syntax.

Shared runtime images have a single build owner (`jupyter`); use the Makefile startup targets rather than building consumer services directly. Consumers use local images only.

## Hadoop FTGO exercise

The three DataNode/NodeManager containers share a Python-enabled Hadoop image built once by `datanode1`. The chapter Makefile builds it before starting workers. `make ftgo-revenue` runs Hadoop Streaming over the seeded HDFS CSV files and verifies per-restaurant totals using WebHDFS. The new notebooks (03–07) inspect live services; 00 remains theoretical capacity planning. No Docker socket is exposed to Jupyter.

## Downloading HDFS files from the browser

Open [NameNode UI](http://localhost:9870), choose **Utilities → Browse the file system**, select a file and click **Download**. The browser gateway forwards WebHDFS redirects to the appropriate DataNode on the same origin. Internal clients continue to use `namenode:9870`. The DataNode HTTP interfaces are also published on localhost ports 9864, 9865 and 9866 respectively (internal HTTP ports 19864–19866). These are not HDFS RPC or block-transfer ports.

After updating Compose, rerun the usual HDFS or Hadoop startup target to recreate the affected containers. No volume reset is required. Only run one of the two chapter stacks at a time because they share host ports. The HTTP endpoints are for the isolated local teaching environment, not production exposure.
