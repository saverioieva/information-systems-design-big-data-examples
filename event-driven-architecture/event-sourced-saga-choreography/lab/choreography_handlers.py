"""Decentralized workflow: each participant subscribes to business facts."""
from lab.application import AggregateApplicationService
from lab.domain import (ValidateAccount, AuthorizeAccount, CreateTicket, ApproveTicket, RejectTicket,
                        ApproveOrder, CancelOrder, CreateDelivery)

class Participant:
    def __init__(self, role, aggregate, routes):
        self.role, self.aggregate, self.routes = role, aggregate, routes
        self.subscriptions = tuple(routes)

    def handle(self, store, event):
        if event["type"] not in self.routes:
            raise ValueError(f"Unexpected {self.role} integration event: {event['type']}")
        command = self.routes[event["type"]](event["order_id"], event["data"])
        _, fresh = AggregateApplicationService(store, self.role, self.aggregate).execute(
            command, message_id=event["message_id"])
        return fresh

HANDLERS = {
    "accounting": Participant("accounting", "AccountAuthorization", {
        "integration.order.created": lambda oid,d: ValidateAccount(oid,d),
        "integration.kitchen.created": lambda oid,d: AuthorizeAccount(oid,float(d["total"]),bool(d.get("reject_payment"))),
    }),
    "kitchen": Participant("kitchen", "KitchenTicket", {
        "integration.accounting.validated": lambda oid,d: CreateTicket(oid,d["restaurant_id"],bool(d.get("reject")),d),
        "integration.accounting.declined": lambda oid,d: RejectTicket(oid),
        "integration.accounting.authorized": lambda oid,d: ApproveTicket(oid),
    }),
    "order": Participant("order", "Order", {
        "integration.accounting.invalid": lambda oid,d: CancelOrder(oid),
        "integration.kitchen.creation_failed": lambda oid,d: CancelOrder(oid),
        "integration.kitchen.rejected": lambda oid,d: CancelOrder(oid),
        "integration.kitchen.approved": lambda oid,d: ApproveOrder(oid),
    }),
    "delivery": Participant("delivery", "Delivery", {
        "integration.order.approved": lambda oid,d: CreateDelivery(oid),
    }),
}
