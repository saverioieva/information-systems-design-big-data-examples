from fastapi import FastAPI, HTTPException

app = FastAPI(title="Delivery Service")

DELIVERIES = {
    "1001": {
        "orderId": "1001",
        "deliveryId": "D-5001",
        "address": "Via Roma 10, Milano",
        "etaMinutes": 25,
        "status": "PICKED_UP",
        "rider": "Sara",
    }
}


@app.get("/deliveries/{order_id}")
async def get_delivery(order_id: str):
    delivery = DELIVERIES.get(order_id)
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found")
    return delivery
