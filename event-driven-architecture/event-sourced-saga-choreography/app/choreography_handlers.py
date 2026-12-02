"""Composition of independent choreography handlers."""
from app.order.adapters.messaging import HANDLER as order_handler
from app.accounting.adapters.messaging import HANDLER as accounting_handler
from app.kitchen.adapters.messaging import HANDLER as kitchen_handler
from app.delivery.adapters.messaging import HANDLER as delivery_handler

HANDLERS = {
    "order": order_handler,
    "accounting": accounting_handler,
    "kitchen": kitchen_handler,
    "delivery": delivery_handler,
}
