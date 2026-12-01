"""Composition root: select an outbound adapter without changing the HTTP API."""
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.application.order_service import OrderService
from app.adapters.inbound.http_api import create_router


def create_app(service: OrderService | None = None) -> FastAPI:
    backend = os.getenv("ORDER_STORE_BACKEND", "eventsourcing")
    if service is None:
        if backend == "mongo":
            from app.adapters.outbound.mongo_order_store import MongoOrderStore
            store = MongoOrderStore()
        elif backend in ("eventsourcing", "postgres"):
            if backend == "postgres":
                os.environ["PERSISTENCE_MODULE"] = "eventsourcing.postgres"
            from app.adapters.outbound.eventsourcing_store import EventsourcingOrderStore
            store = EventsourcingOrderStore()
        else:
            raise ValueError(f"Unknown ORDER_STORE_BACKEND: {backend}")
        service = OrderService(store)
    else:
        backend = "injected"

    @asynccontextmanager
    async def lifespan(app):
        yield
        close = getattr(service.store, "close", None)
        if close:
            close()

    app = FastAPI(title=f"Orders Event Sourcing Service ({backend})", lifespan=lifespan)
    app.include_router(create_router(service))
    return app

app = create_app()
