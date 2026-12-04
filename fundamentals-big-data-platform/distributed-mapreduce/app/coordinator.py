import uuid,time
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from app.infra import DB,publish
app=FastAPI(title='Distributed MapReduce')
class Job(BaseModel):
    documents:list[str]=Field(min_length=1,max_length=2000)
    reducers:int=Field(default=2,ge=1,le=8)
    delay:float=Field(default=0,ge=0,le=5)
@app.get('/health')
def health():
    DB.client.admin.command('ping');return {'status':'ok'}
@app.post('/jobs')
def submit(req:Job):
    if any(len(x)>10000 for x in req.documents): raise HTTPException(422,'Document too large')
    jid=uuid.uuid4().hex
    DB.jobs.insert_one({'_id':jid,**req.model_dump(),'created':time.time()})
    return {'job_id':jid, 'state':'created'}
@app.get('/jobs/latest')
def latest():
    j=DB.jobs.find_one(sort=[('created',-1)])
    if not j: raise HTTPException(404,'No job')
    return {'job_id':j['_id']}
def get_job(jid):
    j=DB.jobs.find_one({'_id':jid})
    if not j: raise HTTPException(404,'Unknown job')
    return j
@app.post('/jobs/{jid}/advance')
def advance(jid:str):
    j=get_job(jid); maps={x['index'] for x in DB.maps.find({'job':jid},{'index':1})}; reds={x['index'] for x in DB.reduces.find({'job':jid},{'index':1})}
    # Idempotent explicit scheduling: at-least-once publication, stable logical IDs.
    if len(maps)<len(j['documents']):
        publish('map',[{'job':jid,'index':i} for i in range(len(j['documents'])) if i not in maps])
    elif len(reds)<j['reducers']:
        publish('reduce',[{'job':jid,'index':i} for i in range(j['reducers']) if i not in reds])
    return status(jid)
@app.get('/jobs/{jid}')
def status(jid:str):
    j=get_job(jid); m=list(DB.maps.find({'job':jid}));r=list(DB.reduces.find({'job':jid}));done=len(r)==j['reducers']
    result={k:v for row in r for k,v in row['result']} if done else None
    # Report values and intermediate keys per reducer for skew inspection.
    load=[sum(v for row in m for k,v in row['buckets'][i]) for i in range(j['reducers'])]
    return {'job_id':jid,'state':'complete' if done else 'reducing' if len(m)==len(j['documents']) else 'mapping','mapped':len(m),'map_total':len(j['documents']),'reduced':len(r),'reduce_total':j['reducers'],'mapper_workers':sorted({x['worker'] for x in m}),'partition_occurrences':load,'elapsed_seconds':round((max(x['finished'] for x in r) if done else time.time())-j['created'],2),'result':result}
