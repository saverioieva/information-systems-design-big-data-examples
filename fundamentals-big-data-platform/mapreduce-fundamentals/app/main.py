from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field
from pymongo import MongoClient

from app.pipeline import Pipeline, StageConflict

app = FastAPI(title='MapReduce Fundamentals')
client = MongoClient('mongodb://mongo:27017/', serverSelectionTimeoutMS=3000)
pipeline = Pipeline(client.lab)


class DocumentIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    content: str = Field(max_length=100000)


@app.get('/health')
def health():
    client.admin.command('ping')
    return {'status': 'ok'}


@app.post('/documents')
def create_document(doc: DocumentIn):
    pipeline.put_document(doc.model_dump())
    return {'status': 'ok', 'name': doc.name}


@app.get('/documents')
def documents():
    return pipeline.documents()


@app.get('/pipeline')
def pipeline_status():
    return pipeline.state()


@app.post('/map')
def map_stage(combiner: bool = False):
    return pipeline.map_stage(combiner)


@app.post('/shuffle')
def shuffle_stage(combiner: bool = False):
    try:
        return pipeline.shuffle_stage(combiner)
    except StageConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post('/reduce')
def reduce_stage(combiner: bool = False):
    try:
        return pipeline.reduce_stage(combiner)
    except StageConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post('/wordcount')
def wordcount(top_n: int | None = Query(None, ge=1), combiner: bool = False):
    result = pipeline.wordcount(combiner)
    return dict(list(result.items())[:top_n]) if top_n else result


@app.get('/comparison')
def comparison():
    return pipeline.comparison()
