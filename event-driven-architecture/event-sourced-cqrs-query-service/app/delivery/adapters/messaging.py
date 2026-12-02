"""Local Saga message-to-command adapter."""
from app.delivery.domain import CreateDelivery, StartDelivery, CompleteDelivery
from app.shared.replies import _execute

class DeliverySagaHandler:
    def handle(self, store, incoming):
        if incoming["type"] != "command.delivery.create":
            raise ValueError("Delivery accepts only the CreateDelivery Saga command")
        return _execute(store, "delivery", "Delivery", incoming,
                        CreateDelivery(incoming["order_id"]), "reply.delivery.created")
