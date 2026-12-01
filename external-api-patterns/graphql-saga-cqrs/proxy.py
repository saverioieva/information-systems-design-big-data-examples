"""Shared HTTP adapter. The GraphQL gateways never access source databases."""
import os
import httpx
from graphql import GraphQLError

URLS = {role: os.getenv(f"{role.upper()}_URL", f"http://{role}:8000")
        for role in ("order", "accounting", "kitchen", "delivery", "history", "orchestrator")}


async def request(role, path, *, payload=None, method="GET", missing_ok=False):
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            response = await client.request(method, URLS[role] + path, json=payload)
    except httpx.RequestError as exc:
        raise GraphQLError(f"{role} service unavailable", extensions={"service": role}) from exc
    if response.status_code == 404 and missing_ok:
        return None
    if response.is_error:
        raise GraphQLError(f"{role}: HTTP {response.status_code}",
                           extensions={"service": role, "httpStatus": response.status_code})
    return response.json()


def order_shape(data):
    if data is None:
        return None
    return {"orderId": data["order_id"], "status": data["status"],
            "consumerId": data["consumer_id"], "restaurantId": data["restaurant_id"],
            "total": data["total"], "version": data["version"],
            "items": [{"menuItemId": i["menu_item_id"], "name": i["name"],
                       "price": i["price"], "quantity": i["quantity"]} for i in data.get("items", [])]}


async def order(order_id):
    return order_shape(await request("order", f"/orders/{order_id}", missing_ok=True))


async def create_order(consumer_id, restaurant_id, items, reject_kitchen=False, reject_account=False, reject_payment=False):
    payload = {"consumer_id": consumer_id, "restaurant_id": restaurant_id,
               "items": [{"menu_item_id": i["menuItemId"], "name": i["name"],
                          "price": i["price"], "quantity": i["quantity"]} for i in items],
               "reject_kitchen": reject_kitchen, "reject_account": reject_account, "reject_payment": reject_payment}
    return order_shape(await request("order", "/orders", method="POST", payload=payload))


async def status(role, order_id):
    endpoints = {"kitchen": "internal/tickets", "accounting": "internal/authorizations",
                 "delivery": "internal/deliveries", "orchestrator": "sagas"}
    data = await request(role, f"/{endpoints[role]}/{order_id}", missing_ok=True)
    return None if data is None else {"status": data["status"], "version": data["version"]}


async def saga(order_id):
    data = await request("orchestrator", f"/sagas/{order_id}", missing_ok=True)
    return None if data is None else {"status": data["status"], "version": data["version"],
                                     "step": data["step"], "pivotPassed": data["pivot_passed"]}


async def order_view(order_id):
    data = await request("history", f"/find-order/{order_id}/cqrs", missing_ok=True)
    if data is None:
        return None
    return {"orderId": data["order_id"], "consumerId": data.get("consumer_id"),
            "restaurantId": data.get("restaurant_id"), "total": data.get("total"),
            "orderStatus": data["order_status"], "paymentStatus": data["payment_status"],
            "kitchenStatus": data["kitchen_status"], "deliveryStatus": data["delivery_status"],
            "updatedAt": data["updated_at"],
            "sourceVersions": [{"source": key, "version": value}
                               for key, value in sorted(data["source_versions"].items())]}


async def update_delivery(order_id, action):
    if action not in ("start", "complete"):
        raise ValueError("Unknown delivery action")
    data = await request("delivery", f"/deliveries/{order_id}/{action}", method="POST")
    return {"status": data["status"], "version": data["version"]}
