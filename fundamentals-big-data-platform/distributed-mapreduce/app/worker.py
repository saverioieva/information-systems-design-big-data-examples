import json,sys,time,socket
from app.infra import DB,connection,QUEUES
from app.model import map_output,reduce_outputs
ROLE=sys.argv[1]
def handle(ch, method, properties, body):
    task=json.loads(body);jid=task['job'];i=task['index'];key=f'{jid}:{i}'
    collection=DB.maps if ROLE=='map' else DB.reduces
    try:
        if not collection.find_one({'_id':key}):
            job=DB.jobs.find_one({'_id':jid})
            if ROLE=='map':
                time.sleep(job['delay']); result={'buckets':map_output(job['documents'][i],job['reducers'])}
            else:
                rows=list(DB.maps.find({'job':jid}))
                if len(rows)!=len(job['documents']): raise RuntimeError('map barrier not satisfied')
                result={'result':list(reduce_outputs([x['buckets'] for x in rows],i).items())}
            # First successful logical output wins. Re-delivery cannot add counts twice.
            collection.update_one({'_id':key},{'$setOnInsert':{'job':jid,'index':i,'worker':socket.gethostname(),'finished':time.time(),**result}},upsert=True)
        ch.basic_ack(method.delivery_tag)
    except Exception as exc:
        print('task retry',key,exc,flush=True);time.sleep(1);ch.basic_nack(method.delivery_tag,requeue=True)
with connection() as conn:
    ch=conn.channel();ch.queue_declare(queue=QUEUES[ROLE],durable=True);ch.basic_qos(prefetch_count=1)
    ch.basic_consume(QUEUES[ROLE],handle);print('worker ready',ROLE);ch.start_consuming()
