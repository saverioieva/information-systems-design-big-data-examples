"""Local Saga message-to-command adapter."""
from app.kitchen.domain import CreateTicket, ApproveTicket, RejectTicket
from app.shared.replies import _execute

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
