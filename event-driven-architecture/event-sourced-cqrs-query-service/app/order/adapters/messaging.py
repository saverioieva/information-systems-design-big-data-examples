"""Local Saga message-to-command adapter."""
from app.order.domain import CreateOrder, ApproveOrder, CancelOrder
from app.shared.replies import _execute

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
