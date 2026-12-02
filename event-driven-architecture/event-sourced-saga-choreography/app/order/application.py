"""Order creation use case."""
from __future__ import annotations
from typing import Any, TYPE_CHECKING
from uuid import uuid4
from app.shared.application import AggregateApplicationService
from app.order.domain import CreateOrder
if TYPE_CHECKING:
    from app.shared.storage import EventStore

def create_order(store: EventStore, payload: dict[str, Any]) -> dict[str, Any]:
    oid = str(uuid4())
    items = payload["items"]
    if not items or any(x["quantity"] <= 0 or x["price"] <= 0 for x in items):
        raise ValueError("The order needs positive-quantity, positive-price items")
    total = round(sum(float(x["price"]) * int(x["quantity"]) for x in items), 2)
    command = CreateOrder(oid, payload["consumer_id"], payload["restaurant_id"],
                          items, total, bool(payload.get("reject_kitchen", False)),
                          bool(payload.get("reject_account", False)), bool(payload.get("reject_payment", False)))
    state, _ = AggregateApplicationService(store, "order", "Order").execute(command)
    # storage.py creates integration.order.created from OrderCreated automatically,
    # and commits it to the same local Outbox transaction as the event.
    return state
