"""Explicit batch scheduler: publish input, wait for maps, publish end markers."""
import time
import uuid
from collections import Counter
from threading import Lock
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from app.datasets import synthetic_documents, sample_documents, reference
from app.infra import DB, MAP_TOPIC, SHUFFLE_TOPIC, indexes, producer, publish
from app.model import PARTITIONS, end_records

app = FastAPI(title='Distributed MapReduce with Kafka')
advance_lock = Lock()  # One coordinator process in this laboratory.


class Dataset(BaseModel):
    count: int = Field(default=256, ge=1, le=2000)
    words: int = Field(default=50000, ge=1, le=200000)
    seed: int = 42
    mode: str = 'synthetic'


class Job(BaseModel):
    dataset_id: str | None = None
    documents: list[str] | None = Field(default=None, min_length=1, max_length=2000)
    fail_once: bool = False


@app.get('/health')
def health():
    DB.client.admin.command('ping')
    return {'status': 'ok'}


def get_record(collection, key):
    row = collection.find_one({'_id': key})
    if row is None:
        raise HTTPException(404, 'Unknown ID')
    return row


def store_dataset(documents, configuration):
    indexes()
    did = uuid.uuid4().hex
    counts = Counter()
    n = 0
    batch = []
    for i, text in enumerate(documents):
        if len(text.encode()) > 4_000_000:
            raise HTTPException(422, 'Document exceeds 4 MB')
        counts.update(reference([text]))
        batch.append({'_id': f'{did}:{i}', 'dataset': did, 'index': i, 'content': text})
        n += 1
        # Keep each document separate and bulk insertion bounded.
        if len(batch) == 8:
            DB.documents.insert_many(batch)
            batch.clear()
    if batch:
        DB.documents.insert_many(batch)
    DB.datasets.insert_one({'_id': did, 'count': n, 'tokens': sum(counts.values()),
                            'reference': sorted(counts.items()), 'configuration': configuration})
    return {'dataset_id': did, 'documents': n, 'tokens': sum(counts.values()),
            'distinct_words': len(counts)}


@app.post('/datasets')
def create_dataset(req: Dataset):
    if req.mode not in ('synthetic', 'sample', 'skew'):
        raise HTTPException(422, 'mode must be synthetic, sample or skew')
    if req.mode == 'synthetic' and req.count * req.words > 50_000_000:
        raise HTTPException(422, 'Limit: 50 million synthetic tokens per dataset')
    docs = (synthetic_documents(req.count, req.words, req.seed) if req.mode == 'synthetic'
            else sample_documents(req.count, req.mode == 'skew'))
    return store_dataset(docs, req.model_dump())


@app.get('/datasets/{did}')
def dataset_status(did: str):
    row = get_record(DB.datasets, did)
    return {'dataset_id': did, 'documents': row['count'], 'tokens': row['tokens'],
            'reference': dict(row['reference']), 'configuration': row['configuration']}


@app.post('/jobs')
def submit(req: Job):
    if (req.dataset_id is None) == (req.documents is None):
        raise HTTPException(422, 'Provide exactly one of dataset_id or documents')
    if req.documents is not None:
        if sum(len(x.encode()) for x in req.documents) > 4_000_000:
            raise HTTPException(422, 'Use /datasets for large generated input')
        did = store_dataset(req.documents, {'mode': 'inline'})['dataset_id']
    else:
        did = req.dataset_id
    ds = get_record(DB.datasets, did)
    jid = uuid.uuid4().hex
    DB.jobs.insert_one({'_id': jid, 'dataset': did, 'count': ds['count'],
                        'fail_once': req.fail_once, 'created': time.time(),
                        'input_published': False, 'end_published': False})
    return {'job_id': jid, 'state': 'created'}


@app.get('/jobs/latest')
def latest():
    j = DB.jobs.find_one(sort=[('created', -1)])
    if not j:
        raise HTTPException(404, 'No job')
    return {'job_id': j['_id']}


@app.post('/jobs/{jid}/advance')
def advance(jid: str):
    with advance_lock:
        j = get_record(DB.jobs, jid)
        if not j['input_published']:
            # Timestamp before publishing, so execution time includes delivery.
            if 'started' not in j:
                j['started'] = time.time()
                DB.jobs.update_one({'_id': jid}, {'$set': {'started': j['started']}})
            publish(producer(), MAP_TOPIC,
                    ((i % PARTITIONS, f'{jid}:{i}', {'job': jid, 'index': i,
                                                     'dataset': j['dataset']})
                     for i in range(j['count'])))
            DB.jobs.update_one({'_id': jid}, {'$set': {'input_published': True}})
        maps = list(DB.maps.find({'job': jid}))
        if len(maps) == j['count'] and not j['end_published']:
            # All map records are written only after broker delivery confirmation.
            # The markers follow every logical pair in each Kafka partition.
            publish(producer(), SHUFFLE_TOPIC, end_records(jid, maps))
            DB.jobs.update_one({'_id': jid}, {'$set': {'end_published': True}})
    return status(jid)


@app.get('/jobs/{jid}')
def status(jid: str):
    j = get_record(DB.jobs, jid)
    maps = list(DB.maps.find({'job': jid}))
    reds = list(DB.reduces.find({'job': jid}))
    done = len(reds) == PARTITIONS
    result = dict(sorted((k, v) for row in reds for k, v in row['result'])) if done else None
    start = j.get('started')
    map_end = max((x['finished'] for x in maps), default=start or 0)
    finish = max((x['finished'] for x in reds), default=0) if done else time.time()
    failure = DB.failures.find_one({'_id': jid})
    return {'job_id': jid, 'dataset_id': j['dataset'],
            'state': 'complete' if done else 'reducing' if len(maps) == j['count'] else
                     'mapping' if start is not None else 'created',
            'mapped': len(maps), 'map_total': j['count'],
            'reduced': len(reds), 'reduce_total': PARTITIONS,
            'mapper_workers': sorted({x['worker'] for x in maps}),
            'reducer_workers': sorted({x['worker'] for x in reds}),
            'partition_occurrences': [sum(x['occurrences'][p] for x in maps) for p in range(PARTITIONS)],
            'raw_pairs': sum(sum(x['occurrences']) for x in maps),
            'shuffled_pairs': sum(sum(x['pairs']) for x in maps),
            'elapsed_seconds': round(finish - start, 4) if start is not None else 0,
            'map_seconds': round(map_end - start, 4) if start is not None and len(maps) == j['count'] else None,
            'tail_seconds': round(finish - map_end, 4) if done else None,
            'injected_failure': {'index': failure['index'], 'worker': failure['worker']} if failure else None,
            'result': result}
