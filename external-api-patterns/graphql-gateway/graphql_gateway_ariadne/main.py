import os
import asyncio
from typing import Any, List

import httpx
from ariadne import (
    QueryType,
    MutationType,
    ObjectType,
    load_schema_from_path,
    make_executable_schema,
)
from ariadne.asgi import GraphQL

ORDER_SERVICE_URL = os.getenv("ORDER_SERVICE_URL", "http://order-service:8001")
KITCHEN_SERVICE_URL = os.getenv("KITCHEN_SERVICE_URL", "http://kitchen-service:8002")
DELIVERY_SERVICE_URL = os.getenv("DELIVERY_SERVICE_URL", "http://delivery-service:8003")
ACCOUNT_SERVICE_URL = os.getenv("ACCOUNT_SERVICE_URL", "http://account-service:8004")

# Load SDL schema from file
type_defs = load_schema_from_path("graphql.schema")

query = QueryType()
mutation = MutationType()
order_type = ObjectType("Order")


# -----------------------------
# Query resolvers (top-level)
# -----------------------------
@query.field("order")
async def resolve_order(*_, orderId: str):
    """Top-level resolver for a single order."""
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{ORDER_SERVICE_URL}/orders/{orderId}",
            timeout=1.0,
        )
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    data = resp.json()
    # Data shape matches the Order type: { orderId, status, items [...] }
    return data


@query.field("orders")
async def resolve_orders(*_, orderIds: List[str]):
    """Batch query that fetches multiple orders in parallel."""
    async with httpx.AsyncClient() as client:
        tasks = [
            client.get(f"{ORDER_SERVICE_URL}/orders/{oid}", timeout=1.0)
            for oid in orderIds
        ]
        responses = await asyncio.gather(*tasks, return_exceptions=True)

    result: List[Any] = []
    for resp in responses:
        if isinstance(resp, Exception):
            continue
        if resp.status_code == 404:
            continue
        resp.raise_for_status()
        data = resp.json()
        result.append(data)
    return result


# -----------------------------
# Field resolvers on Order
# -----------------------------
@order_type.field("kitchen")
async def resolve_order_kitchen(obj, info):
    """Field-level resolver: Order.kitchen."""
    order_id = obj.get("orderId")
    if not order_id:
        return None

    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{KITCHEN_SERVICE_URL}/tickets/{order_id}",
            timeout=1.0,
        )
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp.json()


@order_type.field("delivery")
async def resolve_order_delivery(obj, info):
    """Field-level resolver: Order.delivery."""
    order_id = obj.get("orderId")
    if not order_id:
        return None

    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{DELIVERY_SERVICE_URL}/deliveries/{order_id}",
            timeout=1.0,
        )
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp.json()


@order_type.field("payment")
async def resolve_order_payment(obj, info):
    """Field-level resolver: Order.payment."""
    order_id = obj.get("orderId")
    if not order_id:
        return None

    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{ACCOUNT_SERVICE_URL}/payments/{order_id}",
            timeout=1.0,
        )
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp.json()


# -----------------------------
# Mutation resolvers (top-level)
# -----------------------------
@mutation.field("createOrder")
async def resolve_create_order(*_, items):
    """
    Mutation that creates a new order by calling the Order Service.
    'items' is a list of input objects: [{sku, qty}, ...].
    """
    payload = {
        "items": [
            {"sku": item["sku"], "qty": item["qty"]}
            for item in items
        ]
    }

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{ORDER_SERVICE_URL}/orders",
            json=payload,
            timeout=1.0,
        )
    resp.raise_for_status()
    data = resp.json()
    return data  # again: { orderId, status, items [...] }


# -----------------------------
# Build schema & ASGI app
# -----------------------------
schema = make_executable_schema(
    type_defs,
    query,
    mutation,
    order_type,
)

# Ariadne's ASGI app
app = GraphQL(schema, debug=True)
