"""HTTP adapter owned by order service."""
from __future__ import annotations
from fastapi import APIRouter, HTTPException
from app.shared.http import ROLE, _get, _store
from pydantic import BaseModel, Field
from app.order.application import create_order

router = APIRouter()

class Item(BaseModel):
    menu_item_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    price: float = Field(gt=0)
    quantity: int = Field(gt=0)

class CreateOrder(BaseModel):
    consumer_id: str = Field(min_length=1)
    restaurant_id: str = Field(min_length=1)
    items: list[Item] = Field(min_length=1)
    reject_kitchen: bool = False
    reject_account: bool = False
    reject_payment: bool = False

@router.post("/orders", status_code=201)
def post_order(payload: CreateOrder):
    if ROLE != "order":
        raise HTTPException(status_code=404)
    try:
        return create_order(_store(), payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

@router.get("/orders/{order_id}")
def order(order_id: str):
    if ROLE != "order":
        raise HTTPException(status_code=404)
    return _get("order", order_id)[0]

@router.get("/internal/orders/{order_id}")
def internal_order(order_id: str):
    if ROLE != "order":
        raise HTTPException(status_code=404)
    return _get("order", order_id)[0]
