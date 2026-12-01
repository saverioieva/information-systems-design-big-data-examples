"""Inbound Saga adapters: local domain decisions, durable outcome replies."""
from lab.application import AggregateApplicationService
from lab.domain import (ValidateAccount, AuthorizeAccount, CreateTicket, ApproveTicket,
                        RejectTicket, ApproveOrder, CancelOrder, CreateDelivery, message)
from lab.orchestration import advance_saga


def _execute(store, role, aggregate_type, incoming, command, reply_type):
    def reply_for(state):
        kind = reply_type(state) if callable(reply_type) else reply_type
        return message(kind, incoming["order_id"], {}, saga_id=incoming.get("saga_id", ""),
                       seed=incoming["message_id"])

    _, fresh = AggregateApplicationService(store, role, aggregate_type).execute(
        command, message_id=incoming["message_id"], reply_for=reply_for)
    return fresh


class AccountingSagaHandler:
    def handle(self, store, incoming):
        oid, kind, data = incoming["order_id"], incoming["type"], incoming["data"]
        if kind == "command.account.validate":
            command = ValidateAccount(oid, data)
            # Later retries of validation report its original decision, not a payment failure.
            reply = lambda s: "reply.account.invalid" if s["status"] == "INVALID" else "reply.account.validated"
        elif kind == "command.account.authorize":
            command = AuthorizeAccount(oid, float(data["amount"]), bool(data.get("reject")))
            reply = lambda s: "reply.account.declined" if s["status"] == "DECLINED" else "reply.account.authorized"
        else:
            raise ValueError(f"Unknown Accounting Saga command: {kind}")
        return _execute(store, "accounting", "AccountAuthorization", incoming, command, reply)


class KitchenSagaHandler:
    def handle(self, store, incoming):
        oid, kind, data = incoming["order_id"], incoming["type"], incoming["data"]
        if kind == "command.kitchen.create":
            command = CreateTicket(oid, data["restaurant_id"], bool(data.get("reject")), data)
            reply = lambda s: "reply.kitchen.creation_failed" if s.get("creation_failed") else "reply.kitchen.created"
        elif kind == "command.kitchen.approve":
            command, reply = ApproveTicket(oid), "reply.kitchen.approved"
        elif kind == "command.kitchen.reject":
            command, reply = RejectTicket(oid), "reply.kitchen.rejected"
        else:
            raise ValueError(f"Unknown Kitchen Saga command: {kind}")
        return _execute(store, "kitchen", "KitchenTicket", incoming, command, reply)


class OrderSagaHandler:
    def handle(self, store, incoming):
        oid, kind = incoming["order_id"], incoming["type"]
        if kind == "command.order.approve":
            command, reply = ApproveOrder(oid), "reply.order.approved"
        elif kind == "command.order.cancel":
            command, reply = CancelOrder(oid), "reply.order.cancelled"
        else:
            raise ValueError(f"Unknown Order Saga command: {kind}")
        return _execute(store, "order", "Order", incoming, command, reply)


class DeliverySagaHandler:
    def handle(self, store, incoming):
        if incoming["type"] != "command.delivery.create":
            raise ValueError("Delivery accepts only the CreateDelivery Saga command")
        return _execute(store, "delivery", "Delivery", incoming,
                        CreateDelivery(incoming["order_id"]), "reply.delivery.created")


class SagaOrchestratorHandler:
    def handle(self, store, incoming):
        kind, oid = incoming["type"], incoming["order_id"]
        if kind != "order.created" and not kind.startswith("reply."):
            raise ValueError(f"Unexpected Saga message: {kind}")
        _, fresh = store.execute(role="orchestrator", aggregate_type="SagaOrchestrator",
            aggregate_id=f"saga:{oid}", message_id=incoming["message_id"],
            decide=lambda state: advance_saga(incoming, state))
        return fresh


HANDLERS = {"order": OrderSagaHandler(), "accounting": AccountingSagaHandler(),
            "kitchen": KitchenSagaHandler(), "delivery": DeliverySagaHandler(),
            "orchestrator": SagaOrchestratorHandler()}
