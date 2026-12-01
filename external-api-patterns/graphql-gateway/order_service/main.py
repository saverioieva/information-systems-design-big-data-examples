from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List

app = FastAPI(title="Order Service")


class OrderItemInput(BaseModel):
    sku: str
    qty: int


class CreateOrderInput(BaseModel):
    items: List[OrderItemInput]


# In-memory orders store
ORDERS = {
    "1001": {
        "orderId": "1001",
        "items": [
            {"sku": "PIZZA_MARGHERITA", "qty": 1},
            {"sku": "COLA_CAN", "qty": 2},
        ],
        "status": "CONFIRMED",
    },
    "1002": {
        "orderId": "1002",
        "items": [
            {"sku": "BURGER_CLASSIC", "qty": 1},
        ],
        "status": "PREPARING",
    },
}

_next_id = 2000  # simple in-memory counter for new orders


@app.get("/orders/{order_id}")
async def get_order(order_id: str):
    order = ORDERS.get(order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


@app.post("/orders")
async def create_order(payload: CreateOrderInput):
    """
    Create a new order.
    In a real system this would persist to a database and publish events.
    """
    global _next_id

    order_id = str(_next_id)
    _next_id += 1

    order = {
        "orderId": order_id,
        "items": [item.model_dump() for item in payload.items],
        "status": "CONFIRMED",
    }
    ORDERS[order_id] = order
    return order
