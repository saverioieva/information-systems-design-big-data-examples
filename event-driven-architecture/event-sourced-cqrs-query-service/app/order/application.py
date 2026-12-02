"""Order creation use case."""
from __future__ import annotations
from typing import Any, TYPE_CHECKING
from uuid import uuid4
from app.shared.application import AggregateApplicationService
from app.order.domain import CreateOrder
from app.shared.contracts import message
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

    def start_saga(decision):
        # Forward OrderCreated (business notification), not a foreign domain event.
        return [message("order.created", oid, decision.events[0][1])]

    state, _ = AggregateApplicationService(store, "order", "Order").execute(
        command, message_id=None, messages_for=start_saga,
    )
    return state
