"""Composition of independent Saga handlers."""
from app.order.adapters.messaging import OrderSagaHandler
from app.accounting.adapters.messaging import AccountingSagaHandler
from app.kitchen.adapters.messaging import KitchenSagaHandler
from app.delivery.adapters.messaging import DeliverySagaHandler
from app.orchestrator.adapters.messaging import SagaOrchestratorHandler

HANDLERS = {"order": OrderSagaHandler(), "accounting": AccountingSagaHandler(),
            "kitchen": KitchenSagaHandler(), "delivery": DeliverySagaHandler(),
            "orchestrator": SagaOrchestratorHandler()}
