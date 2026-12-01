from fastapi import FastAPI, HTTPException

app = FastAPI(title="Kitchen Service")

KITCHEN_TICKETS = {
    "1001": {
        "orderId": "1001",
        "ticketId": "K-9001",
        "status": "IN_PREP",
        "station": "PIZZA",
        "chef": "Mario",
    },
    "1002": {
        "orderId": "1002",
        "ticketId": "K-9002",
        "status": "QUEUED",
        "station": "GRILL",
        "chef": "Luigi",
    },
}


@app.get("/tickets/{order_id}")
async def get_ticket(order_id: str):
    ticket = KITCHEN_TICKETS.get(order_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return ticket
