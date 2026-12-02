"""Local choreography subscriptions."""
from app.shared.participant import Participant
from app.order.domain import CreateOrder, ApproveOrder, CancelOrder

HANDLER = Participant("order", "Order", {
        "integration.accounting.invalid": lambda oid,d: CancelOrder(oid),
        "integration.kitchen.creation_failed": lambda oid,d: CancelOrder(oid),
        "integration.kitchen.rejected": lambda oid,d: CancelOrder(oid),
        "integration.kitchen.approved": lambda oid,d: ApproveOrder(oid),
    })
