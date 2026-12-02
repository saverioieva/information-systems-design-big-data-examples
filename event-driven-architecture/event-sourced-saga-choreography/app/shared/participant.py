"""Common integration-event adapter."""
from app.shared.application import AggregateApplicationService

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
