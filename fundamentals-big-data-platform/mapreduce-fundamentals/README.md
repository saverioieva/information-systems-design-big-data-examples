# MapReduce Fundamentals — Word Count in a Microservice

This standalone lab accompanies [Chapter 7 — Big Data Platforms: Fundamentals and Architecture](../README.md). It implements Word Count with the MapReduce programming model. Documents are submitted through a REST API and persisted in MongoDB. Each REST stage reads the stored output of the preceding stage and persists its own output; the computation takes place sequentially in a single Python process. Two local benchmarks compare sequential execution with multicore multiprocessing using the same MapReduce functions: one in memory and one with MongoDB-backed stage boundaries.

## Learning goals

- Understand the input/output contract of Map and Reduce functions.
- Follow intermediate key-value pairs through Map, Shuffle and Reduce and inspect each persisted stage in Mongo Express.
- Observe how independent documents can be processed using the same function.
- Compare intermediate data with and without a local combiner.
- Measure local multicore speedup, process overhead, the effect of dataset size, and the cost of persisting intermediate data.

## Architecture

```mermaid
flowchart LR
    C[Client / demo CLI] -->|HTTP| API[FastAPI]
    API -->|Orchestrate| M[Map per document]
    API -->|Orchestrate| S[Shuffle by key]
    API -->|Orchestrate| R[Reduce per key]
    D[(documents)] --> M --> MP[(mapped)]
    MP --> S --> SH[(shuffled)]
    SH --> R --> O[(results)]
    subgraph DB[MongoDB - lab database]
        D
        MP
        SH
        O
        P[(pipeline status)]
    end
    API --> P
    GUI[Mongo Express] -. Inspect .-> DB
    API -->|JSON response| C
```

| Component | Role | Access |
| --- | --- | --- |
| `api` | REST endpoints, orchestration of the computation | [Swagger UI](http://localhost:8007/docs) |
| `mongo` | Persistent input, intermediate and final collections in `lab` and `lab_benchmark` | Internal `mongo:27017` |
| `mongo-express` | Browser-based database inspection | [Mongo Express](http://localhost:8086) |
| `tools` | On-demand Python CLI for REST demos and local benchmarks | `make` commands |

FastAPI retrieves the documents from MongoDB and applies `map_fn` to each document. The optional combiner operates on each document's mapped pairs before Shuffle. Shuffle reads the saved intermediate pairs; Reduce reads the saved groups. The computation takes place in Python, not inside MongoDB. All stage outputs are persisted and also returned to the caller.

| MongoDB collection | Contents |
| --- | --- |
| `documents` | One record per input document |
| `mapped` | One record per document: raw emitted pairs and intermediate pairs (after the optional combiner) |
| `shuffled` | One record per word: grouped values |
| `results` | One record per word: final count |
| `pipeline` | Last completed stage and combiner setting |

This lab maintains one current pipeline, not a history of jobs. A new input document or a new Map execution invalidates and clears the old derived results. Re-running Shuffle clears Shuffle and Reduce output; re-running Reduce replaces its results. Requests for a missing predecessor or a different combiner setting return HTTP 409. `POST /wordcount` runs all three stages in sequence. The status survives API restarts; stage writes are marked complete only after the output is stored. Use the REST API to modify documents (direct edits in Mongo Express bypass invalidation). The single API process serializes pipeline operations; this is a small teaching example, not a transactional or multi-job production pipeline. Large datasets can exceed MongoDB document-size or memory limits in this REST teaching pipeline. Use the separate benchmarks below for performance experiments; the persistent benchmark stores intermediate arrays in bounded chunks.

### Source code

| File | Responsibility |
| --- | --- |
| [`app/wordcount.py`](app/wordcount.py) | Map, combine, shuffle, reduce and pipeline composition |
| [`app/main.py`](app/main.py) | FastAPI endpoints and stage conflict handling |
| [`app/pipeline.py`](app/pipeline.py) | Persistent Map, Shuffle and Reduce stages; input invalidation and status |
| [`tests/test_pipeline.py`](tests/test_pipeline.py) | Stage dependencies, persistence contract, invalidation and combiner tests using an in-memory collection double |
| [`app/demo.py`](app/demo.py) | HTTP client, sample documents and result verification |
| [`app/local.py`](app/local.py) | Sequential and multicore execution in memory, synthetic dataset generator and shared benchmark reporting |
| [`app/persistent.py`](app/persistent.py) | Local sequential and multicore benchmark with persisted input, Map, Shuffle and Reduce outputs |
| [`tests/test_persistent.py`](tests/test_persistent.py) | Persistent benchmark equivalence, chunking, stage reads and failures using a collection double |
| [`tests/test_local.py`](tests/test_local.py) | Equivalence of sequential and parallel tasks, including combiner and process IDs |
| [`app/console.py`](app/console.py) | Compact JSON presentation for terminal output |
| [`tests/test_wordcount.py`](tests/test_wordcount.py) | Tests of the algorithm and demo client |
| [`docker-compose.yml`](docker-compose.yml) | Services, networking and persistent volume |

## Quick Demo (10 minutes)

Run the following command from `mapreduce-fundamentals/`:

```bash
make demo
```

The command starts the stack, inserts three documents and displays the input, mapped pairs, shuffled groups and reduced result. On a clean database, the expected final result is `data: 4`, `big: 2`, `cloud: 2`. The demo verifies the API responses against the Python reference calculation. Use the step-by-step walkthrough below to reproduce and inspect each operation separately.

The sample document names are `a`, `b`, and `c`. Seeding replaces documents with those names; additional documents are retained and participate in subsequent counts. For the exact sample results, use a fresh database. If the existing data is disposable, `make reset` removes the volume before you start again.

## 1. Start the services and load input data

```bash
make up
make status
make seed
```

`make up` builds the Python image and starts FastAPI, MongoDB and Mongo Express. It does not populate the database: run `make seed` before `make map` on a fresh stack. Otherwise, the arrays are empty and both pair counts are zero. `make seed` sends three `POST /documents` requests to the API:

| Document ID | Content |
| --- | --- |
| `a` | `Big data big` |
| `b` | `Data cloud` |
| `c` | `Cloud data data` |

Open [Mongo Express](http://localhost:8086), select the `lab` database and the `documents` collection, and inspect the three records. Mongo Express does not require credentials in this localhost-only configuration. Each has an `_id` equal to its `name` and a `content` field. Alternatively, open [Swagger UI](http://localhost:8007/docs), expand `GET /documents`, select **Try it out**, then **Execute**. The response contains the stored names and text.

## 2. Execute Map and inspect the emitted pairs

```bash
make map
```

The CLI calls `POST /map`. Each document is passed to the same function, with its name as the input key and its text as the value. The mapper splits on whitespace, removes selected leading/trailing punctuation, converts tokens to lowercase and emits one `(word, 1)` pair per nonempty token.

```python
def map_fn(key, value):
    pairs = []
    for token in value.split():
        word = token.strip(".,;:!?\"'()").lower()
        if word:
            pairs.append((word, 1))
    return pairs
```

Expected terminal output (one `mapped` row per document):

```json
{
  "mapped": [
    [["big", 1], ["data", 1], ["big", 1]],
    [["data", 1], ["cloud", 1]],
    [["cloud", 1], ["data", 1], ["data", 1]]
  ],
  "intermediate": [
    ["big", 1], ["data", 1], ["big", 1],
    ["data", 1], ["cloud", 1], ["cloud", 1],
    ["data", 1], ["data", 1]
  ],
  "raw_pairs": 8,
  "shuffled_pairs": 8
}
```

The `intermediate` array is the flattened sequence of pairs; its line breaks are only for readability. Both counters equal `8` without a combiner. The CLI formats JSON compactly while Swagger exposes the same response data. Repeated words remain separate at this stage. JSON represents Python tuples as arrays.

Refresh Mongo Express and open `lab.mapped`. For example, document `a` contains:

```json
{
  "_id": "a",
  "document": "a",
  "pairs": [["big", 1], ["data", 1], ["big", 1]],
  "intermediate": [["big", 1], ["data", 1], ["big", 1]]
}
```

The `pipeline` record shows `stage: "map"`; `shuffled` and `results` have no records yet (a collection may not appear in Mongo Express until its first insert).

## 3. Execute Shuffle and inspect the groups

```bash
make shuffle
```

`POST /shuffle` reads the persisted `mapped.intermediate` arrays and groups values emitted for the same key:

```python
from collections import defaultdict

def shuffle(pairs):
    groups = defaultdict(list)
    for k, v in pairs:
        groups[k].append(v)
    return dict(sorted(groups.items()))
```

Expected response:

```json
{
  "big": [1, 1],
  "cloud": [1, 1],
  "data": [1, 1, 1, 1]
}
```

Observe that occurrences from different documents are now together. In a distributed MapReduce framework this step also involves partitioning, transfer and sorting; here the groups are constructed in memory and then stored in `lab.shuffled`. For example, `{"_id": "data", "word": "data", "values": [1, 1, 1, 1]}`. Refresh Mongo Express to inspect them. The pipeline status is now `shuffle`.

## 4. Execute Reduce and inspect the final result

```bash
make reduce
```

`POST /reduce` reads the persisted `shuffled` groups and returns the final counts. The reduction function receives a key and the associated values:

```python
def reduce_fn(key, values):
    return key, sum(values)
```

Expected response:

```json
{
  "data": 4,
  "big": 2,
  "cloud": 2
}
```

The API sorts the final result by descending count, then by word for ties. The eight input occurrences have become three aggregated key-value pairs. Inspect `lab.results` in Mongo Express, for example `{"_id": "data", "word": "data", "count": 4}`. The pipeline status is now `reduce` and all three stage outputs are available.

To execute the complete pipeline in a single request instead, run `make wordcount`. This replaces the previous stage outputs and returns the final result. `make down` preserves the collections in the MongoDB volume.

## 5. Compare execution with a combiner

```bash
make compare-combiner
```

A combiner applies a local aggregation before the shuffle. For document `a`, it converts `(big, 1), (data, 1), (big, 1)` into `(big, 2), (data, 1)`. It cannot combine occurrences across different documents; the final Reduce still does that.

Expected response on the sample dataset:

```json
{
  "raw_pairs": 8,
  "with_combiner": 6,
  "equal_results": true,
  "result": {"data": 4, "big": 2, "cloud": 2}
}
```

To persist and inspect the combined pipeline, run:

```bash
make map USE_COMBINER=true
make shuffle USE_COMBINER=true
make reduce USE_COMBINER=true
```

Alternatively, execute the corresponding three Swagger requests with `combiner=true` in that order. `make compare-combiner` compares both algorithms in memory without modifying the current persisted pipeline. The group for `big` becomes `[2]`, and the group for `data` becomes `[1, 1, 2]`. Their sums are unchanged. This works because summation permits partial sums to be combined correctly. In a distributed implementation, fewer intermediate pairs can mean less shuffle traffic; here the counter illustrates the reduction in records, not measured network bytes.

## 6. Explore the REST API

Open [Swagger UI](http://localhost:8007/docs). For every endpoint, expand it, select **Try it out**, fill in the parameters or JSON body and execute.

| Method and path | Purpose |
| --- | --- |
| `POST /documents` | Insert or replace a named document and invalidate previous stages |
| `GET /documents` | List stored input |
| `GET /pipeline` | Inspect the last completed stage and combiner setting |
| `POST /map?combiner=true` | Persist raw and combined pairs; invalidate old downstream output |
| `POST /shuffle?combiner=true` | Read saved Map output and persist groups (same combiner setting) |
| `POST /reduce` | Read saved groups and persist final counts |
| `POST /wordcount?top_n=2` | Run and persist all stages; return the two highest counts |
| `GET /comparison` | Compare counts with and without the combiner without changing stored stage outputs |

Try submitting a fourth document using `POST /documents`:

```json
{"name": "d", "content": "Cloud, DATA!"}
```

Run `make map`, `make shuffle` and `make reduce` again (or simply `make wordcount`). The previous stage outputs have been invalidated. The expected counts become `data: 5`, `cloud: 3`, `big: 2`. Observe the normalization of uppercase words and punctuation. This document will remain in MongoDB after stopping the stack.

## 7. Sequential vs. local multicore execution

The REST API above deliberately executes Map and Reduce sequentially so that intermediate results are easy to inspect. This experiment runs the same `map_fn`, `combine`, `shuffle` and `reduce_fn` functions directly in Python, without HTTP or database operations. It does not change the stored documents.

```mermaid
flowchart TD
    D[Input documents] --> M1[Map task: document 1]
    D --> M2[Map task: document 2]
    D --> M3[Map task: document N]
    M1 --> S[Shuffle in parent process]
    M2 --> S
    M3 --> S
    S --> R1[Reduce task: key 1]
    S --> R2[Reduce task: key 2]
    S --> R3[Reduce task: key K]
    R1 --> O[Word counts]
    R2 --> O
    R3 --> O
```

In sequential mode, the parent runs each task in order. In parallel mode, Python's `ProcessPoolExecutor` schedules independent Map tasks and then Reduce tasks on a pool of worker processes in the **same tools container**. The parent collects map results, performs Shuffle in memory and distributes the resulting key groups to the pool. The pool is reused across the two phases. With the optional combiner, aggregation happens inside each mapper before returning intermediate pairs to the parent.

Independent processes can execute Python CPU-bound work on different cores, unlike threads in the standard GIL-enabled CPython build. This is local parallelism, not execution on multiple networked machines. Shuffle is still centralized; the next lab introduces a broker and independent worker containers.

### Inspect the three-document example

```bash
make demo-sequential
make demo-parallel WORKERS=4
```

Both commands display the same compact Map, Shuffle and Reduce results and verify `data: 4`, `big: 2`, `cloud: 2`. The terminal also reports the process IDs that executed Map and Reduce. With only three tiny documents, one process may execute all available tasks before other workers finish starting. The demo is intended to inspect correctness, not to measure speedup.

### Measure the effect of dataset size

The benchmark generates reproducible synthetic text in memory using a fixed seed and 256 distinct words. Each document is an independent Map task. The benchmark data are not inserted into MongoDB, and only summary metrics are printed. The stored documents and stage outputs remain unchanged for the API walkthrough.

```bash
# Smaller workload: observe process startup and scheduling overhead.
make benchmark DOCUMENTS=128 WORDS=20000

# Default workload: 12.8 million word occurrences.
make benchmark

# Compare a different set of worker counts.
make benchmark WORKER_COUNTS=2,4,8 REPEATS=3
```

| Parameter | Default | Meaning |
| --- | --- | --- |
| `DOCUMENTS` | 256 | Number of independent Map tasks |
| `WORDS` | 50000 | Word occurrences per document |
| `WORKER_COUNTS` | `2,4,8` | Parallel pool sizes; sequential execution is always measured first |
| `REPEATS` | 3 | Measurements per configuration |
| `SEED` | 42 | Reproducible dataset generation |
| `COMBINER` | `--combiner` | Use a local combiner in every measured configuration |

For every configuration, the benchmark verifies final counts against an independently computed reference for the synthetic dataset, checks the total token count, and verifies that the raw and intermediate pair counts are consistent across runs. It reports median wall-clock Map, Shuffle, Reduce and total times, speedup, parallel efficiency, and the median numbers of distinct processes that actually executed Map and Reduce tasks (`Map W` and `Reduce W`):

```text
Workers   Map W Reduce W       Map   Shuffle    Reduce     Total   Speedup  Efficiency
      1     1.0      1.0       ...       ...       ...       ...     1.00x      100.0%
      2     ...      ...       ...       ...       ...       ...       ...         ...
      4     ...      ...       ...       ...       ...       ...       ...         ...
      8     ...      ...       ...       ...       ...       ...       ...         ...
PASS: identical results for all runs (256 distinct words).
```

`Workers` is the configured pool size (1 denotes sequential execution in the parent). `Map W` and `Reduce W` count distinct process IDs per run, then take the median across repetitions. They can be smaller than the configured size and do not measure simultaneous CPU usage. An even number of repetitions can yield a fractional median. The sequential run uses one process for both phases.

Speedup is `T_sequential / T_parallel`; efficiency is `speedup / workers`. Dataset generation and Docker build/startup are outside the timed interval. Worker-process startup, serialization, inter-process communication, task scheduling and pool shutdown are included in total time. The Map interval includes pool setup; total time also includes shutdown, so the phase medians need not sum to the total median.

Compare the smaller and default workloads. On a multicore machine, larger Map tasks may amortize process overhead, while tiny tasks can run faster sequentially. Reduce may still be slower in the process pool because each key has little work after combining. A centralized Shuffle and data transfers also limit speedup. Actual results depend on CPU allocation, memory, host load and runtime. In Docker Desktop, allocate at least four CPUs if possible; CPU affinity alone does not reveal all container CPU quotas.

To investigate the combiner separately, use a smaller workload because uncombined intermediate tuples and groups require much more memory:

```bash
make benchmark DOCUMENTS=32 WORDS=10000 COMBINER=--no-combiner
make benchmark DOCUMENTS=32 WORDS=10000 COMBINER=--combiner
```

Compare both the pair counts and elapsed time. The final Word Count must be identical. Increase the dataset gradually if memory permits. No particular speedup is required for the experiment to succeed.

The local commands automatically build `tools` and use `docker compose run --rm --no-deps`; MongoDB and FastAPI do not need to be running. Alternatively, with Python 3.12 installed, run `python -m app.local benchmark` directly from the lab directory. The local experiment uses only the Python standard library.

## 8. Benchmark with persistent storage

The second benchmark uses the **same dataset generator, Map and Reduce task functions, optional combiner, process pool, and centralized Shuffle algorithm** as the in-memory benchmark. Unlike the REST walkthrough, it can execute Map and Reduce using multiple local processes. Unlike the in-memory benchmark, each phase must reload the previous phase's data from MongoDB. It does not use HTTP or Kafka.

```mermaid
flowchart TD
    D[(documents)] -->|Read| C[Python coordinator]
    C --> M1[Map worker 1]
    C --> M2[Map worker N]
    M1 -->|Pairs| MW[Coordinator: batch writes]
    M2 -->|Pairs| MW
    MW --> MP[(mapped)]
    MP -->|Read| S[Coordinator: Shuffle by key]
    S --> SH[(shuffled)]
    SH -->|Read groups| RC[Coordinator: dispatch Reduce]
    RC --> R1[Reduce worker 1]
    RC --> R2[Reduce worker N]
    R1 --> RW[Coordinator: batch writes]
    R2 --> RW
    RW --> O[(results)]
    O -->|Read back| V[Verify final counts]
```

In both benchmarks, Map and Reduce run in the parent when `Workers=1`, or in a local process pool when `Workers>1`. The parent orchestrates the workflow and is the only MongoDB client. The workers do not independently connect to the database. Keeping Shuffle and storage access centralized makes it possible to observe their overhead and bottleneck effect without introducing a distributed scheduler or broker. MongoDB does not perform MapReduce.

### Run the two experiments

Run these commands from `mapreduce-fundamentals/`. Start with a manageable workload:

```bash
make benchmark-compare DOCUMENTS=32 WORDS=10000 WORKER_COUNTS=2,4,8 REPEATS=3
```

For the default 12.8 million tokens with a combiner enabled:

```bash
make benchmark-compare
```

`benchmark-compare` runs the in-memory benchmark first and the persistent benchmark second, with identical arguments. To run just the persistent benchmark:

```bash
make benchmark-persistent
```

The persistent target builds the existing `tools` image and starts MongoDB and Mongo Express (the API need not be running). Both modes use the parameters in Section 7; the default sequential baseline plus worker pools of 2, 4 and 8 processes are measured independently for each mode. Choose worker counts appropriate for the CPUs allocated to Docker. `COMBINER=--no-combiner` disables the combiner in both modes. Use a smaller dataset without the combiner to limit memory, storage and serialization costs:

```bash
make benchmark-compare DOCUMENTS=32 WORDS=10000 COMBINER=--no-combiner
make benchmark-compare DOCUMENTS=32 WORDS=10000 COMBINER=--combiner
```

### Inspect the actual stored data

Open [Mongo Express](http://localhost:8086) and select **`lab_benchmark`**, not `lab`. This dedicated database is replaced at the beginning of each persistent benchmark invocation; the REST sample data and its stage outputs remain unchanged. After the input is seeded once, only the benchmark stage outputs are replaced before each repetition. Do not run two persistent benchmarks concurrently against the same database or edit its records while it is running.

| Collection | Stored contents |
| --- | --- |
| `documents` | Reproducible input text, one record per synthetic document |
| `mapped` | Effective emitted pairs per document (after combining if enabled), stored in chunks |
| `shuffled` | Values grouped by word, stored in chunks |
| `results` | One final count per word, read back for verification |
| `pipeline` | Worker configuration, combiner setting, raw/effective pair counts, and last completed stage |

The Map and Shuffle arrays are stored in chunks of at most 4,096 pairs or values; insert operations are batched. The raw pair count is recorded, but pre-combiner pairs are not also stored when combining. This matches the intermediate representation used for the in-memory benchmark (unlike the small REST demo, which preserves both representations for inspection). The bounded records avoid approaching MongoDB's [16 MiB BSON document limit](https://www.mongodb.com/docs/v7.0/reference/limits/#bson-documents) for the synthetic vocabulary; input documents are limited to 8 MiB of text and `WORDS` to 900,000. These are size safeguards, not a guarantee of adequate RAM. Shuffle still groups records in memory, and Reduce reconstructs each key's values before summation. This is not an external-memory or distributed MapReduce implementation.

The last repetition's collections remain available after the `tools` container exits. For a small integration experiment with both combiner modes and a real MongoDB server, run `make benchmark-persistent-smoke`. It seeds a separate small benchmark workload and verifies all results; the final combiner-enabled repetition remains in the database.

### Compare the measurements

| Metric | In-memory benchmark | Persistent benchmark |
| --- | --- | --- |
| Input loading | Already in memory | Read from MongoDB during Map |
| Map output | In-memory pairs | Batch writes to `mapped` |
| Shuffle | Group in-memory pairs | Read `mapped`, group, write `shuffled` |
| Reduce | In-memory groups | Read `shuffled`, calculate, write `results`, read counts back |
| Process overhead | Included | Included |
| Dataset generation, seeding, output cleanup, service startup | Excluded | Excluded |

Both tables report median phase and total wall-clock times, observed process counts, speedup and efficiency. Each mode uses its own one-process baseline. To estimate the effect of stage persistence, compare **absolute total times for the same worker count** across the two tables, rather than comparing their speedups alone. The persistent total includes BSON serialization, database requests, acknowledged writes and the final read, not only physical disk latency. MongoDB and the OS can cache data; these are not cold-cache or forced disk-sync measurements. Both modes also include process startup, IPC and shutdown. Timing differences reflect the full execution paths and may vary across machines, repetitions, CPU quotas and cache state. Do not assume that eight workers are faster than four or that persistence necessarily produces a particular slowdown.

All runs must reproduce the same Word Count and pair counts for a given combiner setting. The default synthetic dataset has 12,800,000 tokens. The benchmark reports the measured values at runtime, not predetermined speedups.

## Testing and cleanup

```bash
make test       # unit tests
make smoke      # integration check of REST and stored stages, with/without combiner
make benchmark-persistent-smoke # live database benchmark with both combiner modes
make logs       # recent container logs
make down       # stop stack, preserve MongoDB data
```

`make smoke` requires the running services and only the sample documents. It checks Map, Shuffle and Reduce through the API and reads their records directly from MongoDB in both combiner modes. It leaves the non-combined pipeline available for inspection.

If the API or Mongo Express is unavailable, inspect `make status` and `make logs`, and retry `make up`. Mongo Express 1.0.2 uses `ME_CONFIG_BASICAUTH: "false"` to disable its login prompt. To recreate the database from scratch, run `make reset` (deletes both teaching and benchmark databases in the project volume).

The next lab, [Distributed MapReduce](../distributed-mapreduce/README.md), executes the same programming model using separate worker containers and a task broker.

See [chapter validation notes](../VALIDATION.md) for completed static/unit checks and integration checks still required on a Docker host.
