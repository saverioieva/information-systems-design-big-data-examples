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
