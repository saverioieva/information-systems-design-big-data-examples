"""HTTP entry points expose only data owned by the current service."""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from time import sleep

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from lab.handlers import create_order
from lab.application import AggregateApplicationService
from lab.domain import StartDelivery, CompleteDelivery
from lab.messaging import MessageWorker
from lab.storage import EventStore
from lab.read_model import QueryStore
from lab.kafka_worker import HistoryStreamWorker
from lab.query_api import router as query_router

ROLE = os.getenv("SERVICE_ROLE", "order")
log = logging.getLogger(__name__)


class Item(BaseModel):
    menu_item_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    price: float = Field(gt=0)
    quantity: int = Field(gt=0)


class CreateOrder(BaseModel):
    consumer_id: str = Field(min_length=1)
    restaurant_id: str = Field(min_length=1)
    items: list[Item] = Field(min_length=1)
    reject_kitchen: bool = False
    reject_account: bool = False
    reject_payment: bool = False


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


@app.post("/orders", status_code=201)
def post_order(payload: CreateOrder):
    if ROLE != "order":
        raise HTTPException(status_code=404)
    try:
        return create_order(_store(), payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/orders/{order_id}")
def order(order_id: str):
    if ROLE != "order":
        raise HTTPException(status_code=404)
    return _get("order", order_id)[0]


@app.get("/internal/orders/{order_id}")
def internal_order(order_id: str):
    if ROLE != "order":
        raise HTTPException(status_code=404)
    return _get("order", order_id)[0]


@app.get("/internal/authorizations/{order_id}")
def internal_authorization(order_id: str):
    if ROLE != "accounting":
        raise HTTPException(status_code=404)
    return _get("accounting", order_id)[0]


@app.get("/internal/tickets/{order_id}")
def internal_ticket(order_id: str):
    if ROLE != "kitchen":
        raise HTTPException(status_code=404)
    return _get("kitchen", order_id)[0]


@app.get("/internal/deliveries/{order_id}")
def internal_delivery(order_id: str):
    if ROLE != "delivery":
        raise HTTPException(status_code=404)
    return _get("delivery", order_id)[0]


@app.get("/deliveries/{order_id}")
def delivery(order_id: str):
    return internal_delivery(order_id)


def _update_delivery(order_id: str, command):
    if ROLE != "delivery":
        raise HTTPException(status_code=404)
    _get("delivery", order_id)
    try:
        state, _ = AggregateApplicationService(_store(), "delivery", "Delivery").execute(
            command(order_id), message_id=None)
        return state
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/deliveries/{order_id}/start")
def start_delivery(order_id: str):
    return _update_delivery(order_id, StartDelivery)


@app.post("/deliveries/{order_id}/complete")
def complete_delivery(order_id: str):
    return _update_delivery(order_id, CompleteDelivery)


@app.get("/sagas/{order_id}")
def saga(order_id: str):
    if ROLE != "orchestrator":
        raise HTTPException(status_code=404)
    return _get("orchestrator", f"saga:{order_id}")[0]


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
