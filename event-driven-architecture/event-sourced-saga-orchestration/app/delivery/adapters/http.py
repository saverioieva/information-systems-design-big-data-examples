"""HTTP adapter owned by delivery service."""
from __future__ import annotations
from fastapi import APIRouter, HTTPException
from app.shared.http import ROLE, _get, _store
from app.shared.application import AggregateApplicationService
from app.delivery.domain import StartDelivery, CompleteDelivery

router = APIRouter()

@router.get("/internal/deliveries/{order_id}")
def internal_delivery(order_id: str):
    if ROLE != "delivery":
        raise HTTPException(status_code=404)
    return _get("delivery", order_id)[0]

@router.get("/deliveries/{order_id}")
def delivery(order_id: str):
    return internal_delivery(order_id)

def _update_delivery(order_id: str, command):
    if ROLE != "delivery":
        raise HTTPException(status_code=404)
    _get("delivery", order_id)
    try:
        state, _ = AggregateApplicationService(_store(), "delivery", "Delivery").execute(
            command(order_id), message_id=None)
        return state
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

@router.post("/deliveries/{order_id}/start")
def start_delivery(order_id: str):
    return _update_delivery(order_id, StartDelivery)

@router.post("/deliveries/{order_id}/complete")
def complete_delivery(order_id: str):
    return _update_delivery(order_id, CompleteDelivery)
