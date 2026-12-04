from fastapi import FastAPI, Query
from pydantic import BaseModel, Field
from pymongo import MongoClient
from app.wordcount import run, shuffle, reduce_fn
app=FastAPI(title='MapReduce Fundamentals')
collection=MongoClient('mongodb://mongo:27017/',serverSelectionTimeoutMS=3000).lab.documents
class DocumentIn(BaseModel):
    name: str = Field(min_length=1,max_length=100)
    content: str = Field(max_length=100000)
@app.get('/health')
def health():
    collection.database.client.admin.command('ping')
    return {'status':'ok'}
@app.post('/documents')
def create_document(doc: DocumentIn):
    collection.replace_one({'_id':doc.name},{'_id':doc.name,**doc.model_dump()},upsert=True)
    return {'status':'ok','name':doc.name}
@app.get('/documents')
def documents():
    return list(collection.find({}, {'_id':0}).sort('name',1))
@app.post('/map')
def map_stage(combiner:bool=False):
    data=run(documents(),combiner)
    return {k:data[k] for k in ('mapped','intermediate','raw_pairs','shuffled_pairs')}
@app.post('/shuffle')
def shuffle_stage(combiner:bool=False):
    return run(documents(),combiner)['groups']
@app.post('/reduce')
def reduce_stage(combiner:bool=False):
    return run(documents(),combiner)['result']
@app.post('/wordcount')
def wordcount(top_n:int|None=Query(None,ge=1),combiner:bool=False):
    result=run(documents(),combiner)['result']
    return dict(list(result.items())[:top_n]) if top_n else result
@app.get('/comparison')
def comparison():
    docs=documents(); a,b=run(docs),run(docs,True)
    return {'raw_pairs':a['raw_pairs'],'with_combiner':b['shuffled_pairs'],'equal_results':a['result']==b['result'],'result':a['result']}
