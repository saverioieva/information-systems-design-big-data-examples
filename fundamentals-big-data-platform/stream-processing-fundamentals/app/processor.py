import json
from confluent_kafka import Consumer,KafkaException
from app.store import apply
c=Consumer({'bootstrap.servers':'kafka:19092','group.id':'window-processor','auto.offset.reset':'earliest','enable.auto.commit':False})
c.subscribe(['orders.events'])
try:
    while True:
        m=c.poll(1)
        if m is None:continue
        if m.error():raise KafkaException(m.error())
        event=json.loads(m.value());result=apply(event)
        print(event['event_id'],result,flush=True)
        c.commit(message=m,asynchronous=False)
finally:c.close()
