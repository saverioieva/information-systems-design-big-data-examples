"""Local Saga message-to-command adapter."""
from app.orchestrator.application import advance_saga

class SagaOrchestratorHandler:
    def handle(self, store, incoming):
        kind, oid = incoming["type"], incoming["order_id"]
        if kind != "order.created" and not kind.startswith("reply."):
            raise ValueError(f"Unexpected Saga message: {kind}")
        _, fresh = store.execute(role="orchestrator", aggregate_type="SagaOrchestrator",
            aggregate_id=f"saga:{oid}", message_id=incoming["message_id"],
            decide=lambda state: advance_saga(incoming, state))
        return fresh
