# S3-Compatible Object Storage

Part of [Chapter 7 — Big Data Platforms: Fundamentals and Architecture](../README.md). Run commands from this lab directory unless otherwise indicated.

Explore object storage through the S3 API using a local SeaweedFS service. Unlike a file system, the interface addresses objects by bucket and key; prefixes organize keys logically. Use Boto3 to upload, retrieve, list and copy objects, inspect metadata and generate time-limited access URLs.

## Learning goals

- Distinguish buckets, keys, prefixes, object content and metadata.
- Perform S3 operations and inspect their results.
- Understand copy/delete versus filesystem rename and presigned URLs.
- Verify persistence independently of an API client or compute process.

## Architecture

```mermaid
flowchart LR
  J[JupyterLab / Boto3] -->|S3 HTTP API| S[SeaweedFS]
  B[Browser] -->|Presigned GET| S
  S --> R[(raw bucket)]
  S --> C[(curated bucket)]
  S --> P[(reports bucket)]
  S --> V[(Persistent Docker volume)]
```

| Component | Role |
| --- | --- |
| SeaweedFS | Local S3-compatible endpoint with persistent storage. |
| JupyterLab | Runs Python notebooks and Boto3 API calls. |
| `raw`, `curated`, `reports` | Logical buckets for source data, processed data and reports. |

Containers use `http://seaweedfs:8333`; the host uses `http://localhost:8333`. Lab credentials are access key `lab`, secret `lab-secret`. A single local SeaweedFS service illustrates S3 API behavior; it does not demonstrate multi-zone durability, cloud IAM, or automatic storage tiering.

## Source code

| File | Purpose |
| --- | --- |
| [Makefile](Makefile) | Lab commands. |
| [Shared Compose file](../shared/docker-compose.yml) | S3 and Jupyter services and persistent volume. |
| [S3 utilities](../shared/scripts/s3_tools.py) | Client configuration, readiness, buckets, seed, listing and integration checks. |
| [Dataset generator](../shared/scripts/generate.py) | Reproducible order dataset and manifest. |
| [Object storage notebook](../shared/notebooks/01-object-storage.ipynb) | Interactive S3 operations. |

## Quick learning path

Run from this project directory:

```bash
make demo
```

This starts SeaweedFS and JupyterLab, uploads the dataset, verifies basic S3 operations and lists stored objects. Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab), then run `notebooks/01-object-storage.ipynb` cell by cell. Use the following walkthrough to inspect each operation.

## Step-by-step walkthrough

### 1. Start services and seed buckets

```bash
make up
make seed COUNT=20000
make inspect
```

The first command waits for the S3 endpoint. The second generates a reproducible dataset and uploads it to `raw`; it also creates `curated` and `reports`. The inspection command displays aligned `BUCKET`, `BYTES` and `KEY` columns. On a fresh stack, expect eight objects in `raw`: four `orders/part-*.csv` files, `restaurants.csv`, `documents.txt`, `events.log` and `manifest.json`. Empty buckets are marked `(empty)` and have no object size. Additional objects may be present after other exercises.

### 2. List buckets and upload an object

In the notebook, execute the first cells to list buckets and upload `lab/notes.txt` into `raw`. The API returns the three bucket names (ordering may vary). The notebook performs a `PUT`, a `HEAD` and a `GET`. Expected custom metadata:

```python
{'source': 'lab'}
```

The retrieved content is `b'big data platform'`. `HEAD` reads metadata without downloading the content; `GET` reads the object body.

### 3. Explore prefixes and delimiters

Execute the listing cell. The `orders/` prefix selects the four CSV keys and `lab/` selects `lab/notes.txt` (plus any previous lab objects). Listing with delimiter `/` groups matching keys into common prefixes. Observe how the apparent folders are derived from key strings rather than stored as normal filesystem directories.

### 4. Copy and delete

Run the next cell to copy `raw/lab/notes.txt` into `reports/lab/copied.txt`, verify the bytes and delete the source object. Run `make inspect` again. The copy remains in `reports` while the source no longer appears in `raw`. Copy and delete are separate operations, not an atomic rename.

### 5. Use a presigned URL

The next notebook cell creates an HTML link for a signed `GET` to `reports/lab/copied.txt`, valid for 120 seconds. Open the link in your browser and observe `big data platform` (the browser may display or download the content). It is signed using the host endpoint so the request uses the expected hostname. Generate a new link if it expires. Treat presigned URLs as temporary credentials.

## Graphical interfaces

Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab) and select `notebooks/01-object-storage.ipynb`. Inspect output below each cell, object metadata, lists of keys and the generated clickable URL. Port 8333 is an S3 API endpoint, not a general-purpose management dashboard. Use `make inspect` for a terminal view of bucket contents. The same notebook can be executed non-interactively:

```bash
make notebook
```

This executes the cells using `nbconvert`; the interactive browser step remains yours to perform.

## Further experiments

### Missing keys and expired URLs

In a new notebook cell, attempt to retrieve a non-existent object:

```python
from botocore.exceptions import ClientError
try:
    s.get_object(Bucket='raw', Key='lab/missing.txt')
except ClientError as error:
    print(error.response['Error']['Code'])
```

Observe the not-found error. Open the presigned link after its validity period and inspect the response. Exact error codes and messages can vary across compatible implementations.

### Persistence after restart

From this project directory:

```bash
cd ..
docker compose -f shared/docker-compose.yml --profile s3 restart seaweedfs
make inspect-storage
cd object-storage-fundamentals
```

The stored data remains because the service mounts a named Docker volume. If the endpoint is still initializing, `inspect-storage` waits for readiness. Repeat the notebook listing and compare the results. Restarting a service is different from deleting its volume.

## Testing and cleanup

```bash
make test
make down
```

`make test` performs real PUT, GET, metadata, copy and delete operations and prints `S3 smoke OK` on success. Its temporary smoke objects are removed. `make down` stops the shared infrastructure, preserving named volumes. From the chapter directory, use `make reset` only to deliberately delete shared HDFS and S3 data. Use `make -C .. logs` for service diagnostics.

## References

- [SeaweedFS](https://github.com/seaweedfs/seaweedfs)
- [Amazon S3 API reference](https://docs.aws.amazon.com/AmazonS3/latest/API/Welcome.html)
- [Boto3 S3 reference](https://boto3.amazonaws.com/v1/documentation/api/latest/reference/services/s3.html)

See [chapter validation notes](../VALIDATION.md) for completed static/unit checks and integration checks still required on a Docker host.

### Infrastructure diagnostics

Run `make doctor` to inspect Docker resources, Compose configuration, service status, and Hadoop hostname resolution (when running). `make logs` shows recent shared-stack logs. These commands do not start services or delete data. See the [shared infrastructure guide](../shared/README.md) for restart and smoke-test guidance.
