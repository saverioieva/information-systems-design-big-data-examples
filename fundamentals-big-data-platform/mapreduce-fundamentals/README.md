# MapReduce Fundamentals — Word Count in a Microservice

This standalone lab accompanies [Chapter 7 — Fundamentals of a Modern Big Data Platform](../README.md). It implements Word Count with the MapReduce programming model. Documents are submitted through a REST API and persisted in MongoDB; the computation takes place in a single Python process.

## Learning goals

- Understand the input/output contract of Map and Reduce functions.
- Follow intermediate key-value pairs through Map, Shuffle and Reduce.
- Observe how independent documents can be processed using the same function.
- Compare intermediate data with and without a local combiner.

## Architecture

```mermaid
flowchart LR
    C[Client / demo CLI] -->|HTTP| API[FastAPI]
    API -->|Store and read documents| DB[(MongoDB)]
    subgraph APP[Python computation inside FastAPI]
        M[Map per document] --> S[Shuffle by key]
        S --> R[Reduce per key]
    end
    API --> M
    R --> API
    GUI[Mongo Express] --> DB
    API -->|JSON response| C
```

| Component | Role | Access |
| --- | --- | --- |
| `api` | REST endpoints, orchestration of the computation | [Swagger UI](http://localhost:8007/docs) |
| `mongo` | Persistent document collection `lab.documents` | Internal `mongo:27017` |
| `mongo-express` | Browser-based database inspection | [Mongo Express](http://localhost:8086) |
| `tools` | On-demand Python CLI sending HTTP requests | `make` commands |

FastAPI retrieves the documents from MongoDB, applies `map_fn` to each document, groups the emitted pairs by word and calls `reduce_fn` for each group. The optional combiner operates on each document's mapped pairs before grouping. The computation itself does not run inside MongoDB. Intermediate pairs, groups and final results are computed in memory and returned to the caller; only the input documents are persisted.

### Source code

| File | Responsibility |
| --- | --- |
| [`app/wordcount.py`](app/wordcount.py) | Map, combine, shuffle, reduce and pipeline composition |
| [`app/main.py`](app/main.py) | FastAPI endpoints and MongoDB document storage |
| [`app/demo.py`](app/demo.py) | HTTP client, sample documents and result verification |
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

`make up` builds the Python image and starts FastAPI, MongoDB and Mongo Express. `make seed` sends three `POST /documents` requests to the API:

| Document ID | Content |
| --- | --- |
| `a` | `Big data big` |
| `b` | `Data cloud` |
| `c` | `Cloud data data` |

Open [Mongo Express](http://localhost:8086), select the `lab` database and the `documents` collection, and inspect the three records. Each has an `_id` equal to its `name` and a `content` field. Alternatively, open [Swagger UI](http://localhost:8007/docs), expand `GET /documents`, select **Try it out**, then **Execute**. The response contains the stored names and text.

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

Expected `mapped` output (one list per document):

```json
[
  [["big", 1], ["data", 1], ["big", 1]],
  [["data", 1], ["cloud", 1]],
  [["cloud", 1], ["data", 1], ["data", 1]]
]
```

The response also contains a flattened `intermediate` list and counters `raw_pairs` and `shuffled_pairs`, both equal to `8` without a combiner. Repeated words remain separate at this stage. JSON represents Python tuples as arrays.

## 3. Execute Shuffle and inspect the groups

```bash
make shuffle
```

`POST /shuffle` groups values emitted for the same key:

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

Observe that occurrences from different documents are now together. In a distributed MapReduce framework this step also involves partitioning, transfer and sorting; here the groups are constructed in memory.

## 4. Execute Reduce and inspect the final result

```bash
make reduce
make wordcount
```

`POST /reduce` and `POST /wordcount` return the final counts. The reduction function receives a key and the associated values:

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

The API sorts the final result by descending count, then by word for ties. The eight input occurrences have become three aggregated key-value pairs. Each stage endpoint recomputes from the current input: it is not a persisted intermediate pipeline. Do not modify the input between stage calls when comparing results.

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

Open Swagger UI and execute `POST /shuffle` with `combiner=true`. The group for `big` becomes `[2]`, and the group for `data` becomes `[1, 1, 2]`. Their sums are unchanged. This works because summation permits partial sums to be combined correctly. In a distributed implementation, fewer intermediate pairs can mean less shuffle traffic; here the counter illustrates the reduction in records, not measured network bytes.

## 6. Explore the REST API

Open [Swagger UI](http://localhost:8007/docs). For every endpoint, expand it, select **Try it out**, fill in the parameters or JSON body and execute.

| Method and path | Purpose |
| --- | --- |
| `POST /documents` | Insert or replace a named document |
| `GET /documents` | List stored input |
| `POST /map?combiner=true` | Return raw mapped pairs and combined intermediate pairs |
| `POST /shuffle?combiner=true` | Group intermediate values after optional combining |
| `POST /reduce` | Aggregate all groups |
| `POST /wordcount?top_n=2` | Return the two highest counts |
| `GET /comparison` | Compare counts with and without the combiner |

Try submitting a fourth document using `POST /documents`:

```json
{"name": "d", "content": "Cloud, DATA!"}
```

Run `make reduce` again. The expected counts become `data: 5`, `cloud: 3`, `big: 2`. Observe the normalization of uppercase words and punctuation. This document will remain in MongoDB after stopping the stack.

## Testing and cleanup

```bash
make test       # unit tests
make smoke      # integration assertion; requires running services and only the sample documents
make logs       # recent container logs
make down       # stop stack, preserve MongoDB data
```

If the API or Mongo Express is unavailable, inspect `make status` and `make logs`, and retry `make up`. To recreate the database from scratch, run `make reset` (deletes the project's persistent documents).

The next lab, [Distributed MapReduce](../distributed-mapreduce/README.md), executes the same programming model using separate worker containers and a task broker.
