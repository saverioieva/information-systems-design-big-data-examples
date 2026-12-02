from fastapi import FastAPI, HTTPException

app = FastAPI(title="Account Service")

PAYMENTS = {
    "1001": {
        "orderId": "1001",
        "paymentId": "P-7001",
        "amount": 21.50,
        "currency": "EUR",
        "method": "CARD",
        "status": "PAID",
    },
    "1002": {
        "orderId": "1002",
        "paymentId": "P-7002",
        "amount": 9.90,
        "currency": "EUR",
        "method": "CASH",
        "status": "PENDING",
    },
}


@app.get("/payments/{order_id}")
async def get_payment(order_id: str):
    payment = PAYMENTS.get(order_id)
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    return payment
