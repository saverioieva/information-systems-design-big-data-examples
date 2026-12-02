"""Local choreography subscriptions."""
from app.shared.participant import Participant
from app.delivery.domain import CreateDelivery, StartDelivery, CompleteDelivery

HANDLER = Participant("delivery", "Delivery", {
        "integration.order.approved": lambda oid,d: CreateDelivery(oid),
    })
