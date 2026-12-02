"""Local choreography subscriptions."""
from app.shared.participant import Participant
from app.kitchen.domain import CreateTicket, ApproveTicket, RejectTicket

HANDLER = Participant("kitchen", "KitchenTicket", {
        "integration.accounting.validated": lambda oid,d: CreateTicket(oid,d["restaurant_id"],bool(d.get("reject")),d),
        "integration.accounting.declined": lambda oid,d: RejectTicket(oid),
        "integration.accounting.authorized": lambda oid,d: ApproveTicket(oid),
    })
