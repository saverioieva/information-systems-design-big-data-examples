"""HTTP adapter owned by accounting service."""
from __future__ import annotations
from fastapi import APIRouter, HTTPException
from app.shared.http import ROLE, _get, _store

router = APIRouter()

@router.get("/internal/authorizations/{order_id}")
def internal_authorization(order_id: str):
    if ROLE != "accounting":
        raise HTTPException(status_code=404)
    return _get("accounting", order_id)[0]
