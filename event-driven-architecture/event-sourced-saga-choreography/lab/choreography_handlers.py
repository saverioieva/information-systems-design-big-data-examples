"""Choreography event handlers: react to business facts, issue local commands.

No Saga Orchestrator, Saga command channel, or shared mutable state exists.
Each handler operates only on its own service's Aggregate and PostgreSQL DB.
"""
from __future__ import annotations

from typing import Any, TYPE_CHECKING
from lab.application import AggregateApplicationService
from lab.domain import AuthorizeAccount, VoidAuthorization, PrepareTicket, ApproveOrder, CancelOrder
if TYPE_CHECKING:
    from lab.storage import EventStore


class AccountingEventHandler:
    subscriptions = ("integration.order.created", "integration.kitchen.rejected")

    def handle(self, store: EventStore, event: dict[str, Any]) -> bool:
        kind, data, oid = event["type"], event["data"], event["order_id"]
        if kind == "integration.order.created":
            command = AuthorizeAccount(oid, float(data["total"]),
                                        data["restaurant_id"], bool(data.get("reject", False)))
        elif kind == "integration.kitchen.rejected":
            command = VoidAuthorization(oid)
        else:
            raise ValueError(f"Unexpected Accounting integration event: {kind}")
        _, processed = AggregateApplicationService(store, "accounting", "AccountAuthorization").execute(
            command, message_id=event["message_id"])
        return processed


class KitchenEventHandler:
    subscriptions = ("integration.accounting.authorized",)

    def handle(self, store: EventStore, event: dict[str, Any]) -> bool:
        if event["type"] != "integration.accounting.authorized":
            raise ValueError(f"Unexpected Kitchen integration event: {event['type']}")
        data = event["data"]
        command = PrepareTicket(event["order_id"], data["restaurant_id"],
                                bool(data.get("reject_kitchen", False)))
        _, processed = AggregateApplicationService(store, "kitchen", "KitchenTicket").execute(
            command, message_id=event["message_id"])
        return processed


class OrderEventHandler:
    subscriptions = ("integration.kitchen.accepted", "integration.accounting.voided")

    def handle(self, store: EventStore, event: dict[str, Any]) -> bool:
        kind, oid = event["type"], event["order_id"]
        if kind == "integration.kitchen.accepted":
            command = ApproveOrder(oid)
        elif kind == "integration.accounting.voided":
            command = CancelOrder(oid)
        else:
            raise ValueError(f"Unexpected Order integration event: {kind}")
        _, processed = AggregateApplicationService(store, "order", "Order").execute(
            command, message_id=event["message_id"])
        return processed


HANDLERS = {
    "order": OrderEventHandler(),
    "accounting": AccountingEventHandler(),
    "kitchen": KitchenEventHandler(),
}
