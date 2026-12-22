# Shared infrastructure

Common Docker Compose stack, configuration, datasets, runtime images, Hive SQL, scripts and tests for the seven labs. Run shared Make targets here; use the [chapter guide](../README.md) for the learning path. Each lab has its own notebooks and Makefile. Jupyter uses a persistent Docker workspace at `/workspace`, with lab notebooks at `/workspace/<lab-name>/notebooks`. See [validation](VALIDATION.md).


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

## Choosing an infrastructure path

Use the lab-level Makefiles for the guided exercises. Shared targets below are useful for diagnosis or custom demonstrations; they are alternatives, not a mandatory sequence.

| Shared target | Services / purpose |
|---|---|
| `make hive-up` | Hive, HDFS, YARN and JupyterLab |
| `make hive-s3-up` | Hive stack plus S3 |
| `make spark-hdfs-up WORKERS=2` | Spark Standalone, HDFS and JupyterLab |
| `make spark-s3-up WORKERS=2` | Spark Standalone, S3 and JupyterLab |
| `make hive-spark-up WORKERS=2` | Both SQL engines and shared Hive catalog |
| `make iceberg-up WORKERS=2` | Spark/S3 plus JDBC catalog database |
| `make seed-hdfs COUNT=20000` / `make seed-s3 COUNT=20000` | Generate and upload deterministic input |

Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab) after starting the selected stack. For deployment-mode experiments use the RDD lab's `make up-deployment` target. Stop active kernels before changing infrastructure. For a comparison of both stores, seed with identical counts and seed values.

## Hive on object storage

`make hive-s3-up`, `make hive-s3-seed`, `make hive-s3-setup` and `make smoke-hive-s3` support the [Hive S3 lab](../hive-object-storage/). Hive and YARN worker images include version-matched S3A dependencies; the existing HDFS warehouse remains unchanged.

## Startup diagnostics and regression checks

- Run `make doctor` from a lab to inspect the shared stack without starting or deleting services. Optional stopped services are expected; inspect the reported status and health.
- ResourceManager startup waits for hostname resolution and its RPC port before workers start. HistoryServer checks its Docker service address; its bind host remains `0.0.0.0`.
- If ResourceManager exits with `UnknownHostException`, recreate only that service from the shared Compose directory: `ENABLE_YARN=true docker compose --profile hadoop up -d --force-recreate --no-deps resourcemanager`. Then retry the lab's `make up`.
- Run the existing `make smoke-all` from `shared/` on a dedicated teaching stack. It runs real jobs and stops services at the end; it is not a read-only diagnostic. Repeat after a normal shutdown to check reuse of existing volumes.
- `down` preserves named volumes; `reset` deletes them, including notebook workspaces. Do not reset to fix a DNS or health-check failure.
- Notebook originals are read-only; existing working copies are intentionally preserved across restarts. To test isolation, edit a working copy in JupyterLab, restart it, and verify both persistence and an unchanged original with `git diff -- '*.ipynb'`.
- S3A compatibility must be verified by running the relevant Hive/Spark smoke tests, not merely by validating Compose syntax.

The shared Spark runtime image has a single build owner (`jupyter`); use the Makefile startup targets rather than building consumer services directly. Consumers use local images only.

## Downloading HDFS files from the browser

Open [NameNode UI](http://localhost:9870), choose **Utilities → Browse the file system**, select a file and click **Download**. The browser gateway forwards WebHDFS redirects to the appropriate DataNode on the same origin. Internal clients continue to use `namenode:9870`. The DataNode HTTP interfaces are also published on localhost ports 9864, 9865 and 9866 respectively (internal HTTP ports 19864–19866). These are not HDFS RPC or block-transfer ports.

After updating Compose, rerun the usual HDFS or Hadoop startup target to recreate the affected containers. No volume reset is required. Only run one of the two chapter stacks at a time because they share host ports. The HTTP endpoints are for the isolated local teaching environment, not production exposure.
