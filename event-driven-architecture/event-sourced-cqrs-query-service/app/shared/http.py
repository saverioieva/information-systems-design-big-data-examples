"""HTTP entry points expose only data owned by the current service."""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from time import sleep

from fastapi import FastAPI, HTTPException

from app.shared.messaging import MessageWorker
from app.shared.storage import EventStore
from app.query.read_model import QueryStore
from app.query.kafka_worker import HistoryStreamWorker
from app.query.query_api import router as query_router

ROLE = os.getenv("SERVICE_ROLE", "order")
log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db = QueryStore() if ROLE == "history" else EventStore()
    for attempt in range(30):
        try:
            db.ensure_schema()
            break
        except Exception:
            if attempt == 29:
                raise
            sleep(1)
    worker = HistoryStreamWorker(db) if ROLE == "history" else MessageWorker(ROLE, db)
    worker.start()
    if ROLE == "history":
        app.state.query_store = db
    else:
        app.state.event_store = db
    app.state.worker = worker
    yield
    worker.stop()
    if isinstance(db, EventStore):
        db.close()
    elif isinstance(db, QueryStore):
        db.client.close()


app = FastAPI(title=f"Event-Sourced Saga + Order History — {ROLE}", lifespan=lifespan)
if ROLE == "history":
    app.include_router(query_router)


def _store() -> EventStore:
    return app.state.event_store


def _get(role: str, stream: str, *, include_history=False):
    state, history = _store().read(role, stream, include_history=include_history)
    if not state["exists"]:
        raise HTTPException(status_code=404, detail="Aggregate not found")
    return state, history


@app.get("/health")
def health():
    return {"status": "ok", "service": ROLE}


@app.get("/events/{order_id}")
def events(order_id: str):
    if ROLE == "history":
        raise HTTPException(status_code=404)
    if ROLE == "orchestrator":
        stream = f"saga:{order_id}"
    else:
        stream = order_id
    return {"service": ROLE, "aggregate_id": stream,
            "events": _get(ROLE, stream, include_history=True)[1]}


@app.get("/internal/stats")
def stats():
    if ROLE == "history":
        return {"service": ROLE, **app.state.query_store.stats()}
    return {"service": ROLE, **_store().stats()}


@app.post("/internal/requeue-integration")
def requeue_integration():
    if os.getenv("LAB_ADMIN_ENABLED", "0") != "1":
        raise HTTPException(status_code=403, detail="Demo admin endpoint disabled")
    return {"service": ROLE, "requeued": _store().requeue_integration()}
