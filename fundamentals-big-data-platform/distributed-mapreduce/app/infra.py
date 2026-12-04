import json
import pika
from pymongo import MongoClient
DB=MongoClient('mongodb://mongo:27017/',serverSelectionTimeoutMS=5000).distributed
QUEUES={'map':'map.tasks','reduce':'reduce.tasks'}
def connection():
    return pika.BlockingConnection(pika.ConnectionParameters('rabbitmq',credentials=pika.PlainCredentials('lab','lab'),heartbeat=60,blocked_connection_timeout=30))
def publish(role, tasks):
    with connection() as conn:
        ch=conn.channel(); ch.queue_declare(queue=QUEUES[role],durable=True); ch.confirm_delivery()
        for task in tasks:
            ch.basic_publish('',QUEUES[role],json.dumps(task).encode(),pika.BasicProperties(delivery_mode=2),mandatory=True)
