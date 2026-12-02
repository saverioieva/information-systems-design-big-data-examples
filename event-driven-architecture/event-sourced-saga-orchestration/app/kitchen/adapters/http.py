"""HTTP adapter owned by kitchen service."""
from __future__ import annotations
from fastapi import APIRouter, HTTPException
from app.shared.http import ROLE, _get, _store

router = APIRouter()

@router.get("/internal/tickets/{order_id}")
def internal_ticket(order_id: str):
    if ROLE != "kitchen":
        raise HTTPException(status_code=404)
    return _get("kitchen", order_id)[0]
