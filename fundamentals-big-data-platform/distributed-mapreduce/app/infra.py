"""Kafka transport and MongoDB durable, idempotent application state."""
import json
import os
import socket
from confluent_kafka import Producer, Consumer, KafkaException
from pymongo import MongoClient
from app.model import PARTITIONS

DB = MongoClient('mongodb://mongo:27017/', serverSelectionTimeoutMS=5000).distributed_kafka
BOOTSTRAP = os.getenv('KAFKA_BOOTSTRAP', 'kafka:19092')
MAP_TOPIC = 'map-input'
SHUFFLE_TOPIC = 'map-output'
GROUPS = {'map': 'mapreduce-mappers', 'reduce': 'mapreduce-reducers'}


def indexes():
    DB.documents.create_index([('dataset', 1), ('index', 1)], unique=True)
    DB.maps.create_index('job')
    DB.shuffle.create_index([('job', 1), ('partition', 1)])
    DB.reduces.create_index('job')
    DB.jobs.create_index('created')


def producer():
    return Producer({'bootstrap.servers': BOOTSTRAP, 'enable.idempotence': True,
                     'acks': 'all', 'compression.type': 'lz4',
                     'linger.ms': 5, 'message.timeout.ms': 60000})


def publish(client, topic, records):
    """Confirm every record before reporting success; retry on queue saturation."""
    errors = []
    def delivered(err, msg):
        if err is not None:
            errors.append(str(err))
    for p, key, value in records:
        while True:
            try:
                client.produce(topic, partition=p, key=key.encode(),
                               value=json.dumps(value, separators=(',', ':')).encode(),
                               on_delivery=delivered)
                break
            except BufferError:
                client.poll(0.1)
        client.poll(0)
    if client.flush(65) or errors:
        raise RuntimeError(f'Kafka publication failed: {errors[:3]}')


def consumer(role):
    return Consumer({'bootstrap.servers': BOOTSTRAP, 'group.id': GROUPS[role],
                     'client.id': socket.gethostname(), 'auto.offset.reset': 'earliest',
                     'enable.auto.commit': False, 'enable.auto.offset.store': False,
                     'session.timeout.ms': 10000, 'max.poll.interval.ms': 600000})


def check_message(msg):
    if msg.error():
        raise KafkaException(msg.error())
    return json.loads(msg.value())


def commit(client, **kwargs):
    offsets = client.commit(asynchronous=False, **kwargs)
    if offsets is None or any(p.error is not None for p in offsets):
        raise RuntimeError(f'Offset commit failed: {offsets}')
