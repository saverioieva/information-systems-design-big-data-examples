"""Inbound integration-message dispatch; business handlers live with each service."""
from __future__ import annotations
from typing import Any, TYPE_CHECKING
from app.order.application import create_order
from app.choreography_handlers import HANDLERS
if TYPE_CHECKING:
    from app.shared.storage import EventStore

def handle_delivery(store: EventStore, role: str, event: dict[str, Any]) -> bool:
    if not all(field in event for field in ("message_id", "order_id", "type", "data")):
        raise ValueError("Invalid integration event envelope")
    if role not in HANDLERS:
        raise ValueError(f"Unknown participant: {role}")
    return HANDLERS[role].handle(store, event)
