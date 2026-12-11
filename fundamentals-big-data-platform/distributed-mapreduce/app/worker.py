"""Independent Kafka consumer groups for Map and partitioned Reduce."""
import os
import socket
import sys
import time
from confluent_kafka import TopicPartition
from pymongo import UpdateOne
from pymongo.errors import DuplicateKeyError
from app.infra import (DB, MAP_TOPIC, SHUFFLE_TOPIC, check_message, commit,
                       consumer, indexes, producer, publish)
from app.model import contribution_id, partition, shuffle_records, validate_reduction, reduce_partition

HOST = socket.gethostname()


def handle_map(task, output):
    jid, index = task['job'], task['index']
    key = f'{jid}:{index}'
    if DB.maps.find_one({'_id': key}):
        return  # Already confirmed and persisted; safe to commit replay.
    job = DB.jobs.find_one({'_id': jid})
    doc = DB.documents.find_one({'_id': f"{task['dataset']}:{index}"})
    records, pairs, occurrences = shuffle_records(jid, index, doc['content'])
    publish(output, SHUFFLE_TOPIC, records)
    # Deliberately crash once per fault-test job after Kafka confirms the pairs
    # but before recording completion or committing the input offset.
    if job['fail_once']:
        try:
            DB.failures.insert_one({'_id': jid, 'index': index, 'worker': HOST})
        except DuplicateKeyError:
            pass
        else:
            print(f'Injected crash after publishing map {key}, before offset commit', flush=True)
            os._exit(17)
    DB.maps.update_one({'_id': key}, {'$setOnInsert': {'job': jid, 'index': index,
                       'pairs': pairs, 'occurrences': occurrences, 'worker': HOST,
                       'finished': time.time()}}, upsert=True)


def persist_pairs(pending):
    if pending:
        DB.shuffle.bulk_write([UpdateOne({'_id': contribution_id(record)},
                              {'$setOnInsert': {**record, 'partition': p}}, upsert=True)
                              for p, record in pending], ordered=False)
        pending.clear()


def finish_partition(marker):
    jid, p = marker['job'], marker['partition']
    key = f'{jid}:{p}'
    if DB.reduces.find_one({'_id': key}):
        return
    # Data was routed by Kafka; reduce only this partition's durable staging area.
    counts, unique_pairs = reduce_partition(DB.shuffle.find(
        {'job': jid, 'partition': p}, {'word': 1, 'count': 1}))
    validate_reduction(marker, unique_pairs, sum(counts.values()))
    DB.reduces.update_one({'_id': key}, {'$setOnInsert': {'job': jid, 'index': p,
                          'worker': HOST, 'finished': time.time(),
                          'result': sorted(counts.items())}}, upsert=True)


def reduce_batch(client, messages):
    pending, offsets = [], {}
    for msg in messages:
        record = check_message(msg)
        p = msg.partition()
        if record['kind'] == 'pair':
            if partition(record['word']) != p:
                raise RuntimeError('Incorrect shuffle partition')
            pending.append((p, record))
        elif record['kind'] == 'end':
            if record['partition'] != p:
                raise RuntimeError('Incorrect end marker partition')
            persist_pairs(pending)
            finish_partition(record)
        else:
            raise RuntimeError('Unknown shuffle message')
        offsets[(msg.topic(), p)] = msg.offset() + 1
    persist_pairs(pending)
    if offsets:
        commit(client, offsets=[TopicPartition(t, p, o) for (t, p), o in offsets.items()])


def main(role):
    indexes()
    client = consumer(role)
    client.subscribe([MAP_TOPIC if role == 'map' else SHUFFLE_TOPIC])
    output = producer() if role == 'map' else None
    print(f'{role} worker ready: {HOST}', flush=True)
    try:
        while True:
            if role == 'map':
                msg = client.poll(1)
                if msg is not None:
                    handle_map(check_message(msg), output)
                    commit(client, message=msg)
            else:
                messages = client.consume(num_messages=500, timeout=0.25)
                if messages:
                    reduce_batch(client, messages)
    finally:
        client.close()


if __name__ == '__main__':
    main(sys.argv[1])
