"""Pure, event-sourced Create Order Saga. Successful authorization is the pivot."""
from app.domain import Decision, message


def advance_saga(incoming, state):
    kind, oid = incoming["type"], incoming["order_id"]
    result = Decision()
    if kind == "order.created":
        if state["exists"]:
            return result
        ctx = incoming["data"]
        result.events.append(("SagaOrchestratorCreated", {"order_id": oid, "context": ctx}))
        next_step, route, payload = "VALIDATING", "command.account.validate", ctx
    else:
        if state.get("status") != "RUNNING":
            return result
        ctx = state["context"]
        transitions = {
            ("VALIDATING", "reply.account.validated"): ("CREATING_TICKET", "command.kitchen.create", ctx),
            ("VALIDATING", "reply.account.invalid"): ("CANCELLING", "command.order.cancel", {}),
            ("CREATING_TICKET", "reply.kitchen.created"): ("AUTHORIZING", "command.account.authorize", {"amount": ctx["total"], "reject": ctx.get("reject_payment", False)}),
            ("CREATING_TICKET", "reply.kitchen.creation_failed"): ("CANCELLING", "command.order.cancel", {}),
            ("AUTHORIZING", "reply.account.declined"): ("REJECTING_TICKET", "command.kitchen.reject", {}),
            ("REJECTING_TICKET", "reply.kitchen.rejected"): ("CANCELLING", "command.order.cancel", {}),
            ("AUTHORIZING", "reply.account.authorized"): ("APPROVING_TICKET", "command.kitchen.approve", {}),
            ("APPROVING_TICKET", "reply.kitchen.approved"): ("APPROVING_ORDER", "command.order.approve", {}),
            ("APPROVING_ORDER", "reply.order.approved"): ("CREATING_DELIVERY", "command.delivery.create", {}),
        }
        key = (state.get("step"), kind)
        if key in (("CREATING_DELIVERY", "reply.delivery.created"), ("CANCELLING", "reply.order.cancelled")):
            result.events.extend([("SagaReplyReceived", {"reply_type": kind}),
                ("SagaCompleted" if kind == "reply.delivery.created" else "SagaCompensated", {"order_id": oid})])
            return result
        if key not in transitions:
            return result
        next_step, route, payload = transitions[key]
        result.events.append(("SagaReplyReceived", {"reply_type": kind}))
    cmd = message(route, oid, payload, saga_id=f"saga:{oid}")
    result.events.append(("SagaCommandRequested", {"step": next_step, "command_type": route, "message_id": cmd["message_id"]}))
    result.messages.append(cmd)
    return result
