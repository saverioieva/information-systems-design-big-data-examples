from fastapi import FastAPI
from app.store import inspect
app=FastAPI(title='Stream Processing Fundamentals')
@app.get('/runs/{run_id}')
def results(run_id:str):return inspect(run_id)
