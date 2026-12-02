"""Pure mapping from immutable integration events to query-optimized columns."""
from __future__ import annotations

from typing import Any


def changes_for(kind: str, data: dict[str, Any]) -> dict[str, Any]:
    if kind == "integration.order.created":
        return {"consumer_id": data["consumer_id"], "restaurant_id": data["restaurant_id"],
                "total": data["total"], "order_status": "PENDING"}
    if kind == "integration.order.approved":
        return {"order_status": "APPROVED"}
    if kind == "integration.order.cancelled":
        return {"order_status": "CANCELLED"}
    if kind == "integration.accounting.validated":
        return {"payment_status": "VALIDATED"}
    if kind == "integration.accounting.invalid":
        return {"payment_status": "INVALID"}
    if kind == "integration.accounting.declined":
        return {"payment_status": "DECLINED"}
    if kind == "integration.accounting.authorized":
        return {"payment_status": "AUTHORIZED"}
    if kind == "integration.accounting.voided":
        return {"payment_status": "VOIDED"}
    if kind == "integration.kitchen.created":
        return {"kitchen_status": "CREATED"}
    if kind == "integration.kitchen.creation_failed":
        return {"kitchen_status": "REJECTED"}
    if kind == "integration.kitchen.approved":
        return {"kitchen_status": "APPROVED"}
    if kind == "integration.kitchen.rejected":
        return {"kitchen_status": "REJECTED"}
    if kind == "integration.delivery.created":
        return {"delivery_status": "CREATED"}
    if kind == "integration.delivery.started":
        return {"delivery_status": "STARTED"}
    if kind == "integration.delivery.completed":
        return {"delivery_status": "COMPLETED"}
    raise ValueError(f"Unsupported integration event: {kind}")


class ProjectionNotReady(Exception):
    """The requested event has not yet been incorporated into this view."""
