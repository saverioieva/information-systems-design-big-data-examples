"""Common command execution and Saga reply adapter."""
from app.shared.application import AggregateApplicationService
from app.shared.contracts import message

def _execute(store, role, aggregate_type, incoming, command, reply_type):
    def reply_for(state):
        kind = reply_type(state) if callable(reply_type) else reply_type
        return message(kind, incoming["order_id"], {}, saga_id=incoming.get("saga_id", ""),
                       seed=incoming["message_id"])

    _, fresh = AggregateApplicationService(store, role, aggregate_type).execute(
        command, message_id=incoming["message_id"], reply_for=reply_for)
    return fresh
