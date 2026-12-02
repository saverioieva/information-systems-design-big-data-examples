"""Show why the creation token and the terminal Saga token are different."""
import argparse
import json
import time

import httpx

from scripts.compare import QUERY, LAST_ORDER, comparison
from scripts.demo import URLS, wait_for_saga

TOKEN_FILE = "/shared/saga-consistency-token.json"


def query(client, oid, event_id=None, saga_token=None):
    params = []
    if event_id is not None:
        params.append(("event_id", event_id))
    if saga_token is not None:
        params.append(("saga_token", saga_token))
    return client.get(f"{QUERY}/find-order/{oid}/cqrs", params=params)


def wait_for_view(client, oid, *, event_id=None, saga_token=None):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        response = query(client, oid, event_id, saga_token)
        if response.status_code == 200:
            return response.json()
        assert response.status_code == 409, response.text
        time.sleep(0.5)
    raise RuntimeError("Projection did not incorporate the requested events")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["before-delivery", "stale", "ready"])
    args = parser.parse_args()
    with httpx.Client(timeout=6) as client:
        if args.action == "before-delivery":
            # Delivery is stopped but the bridge and Query API are running.
            response = client.post(URLS["order"] + "/orders", json={
                "consumer_id": "consumer-101", "restaurant_id": "restaurant-4",
                "items": [{"menu_item_id": "pizza", "name": "Pizza", "price": 18, "quantity": 1}]})
            response.raise_for_status()
            data = response.json()
            oid, eid = data["order_id"], data["event_id"]
            token = data["saga_token"]
            assert token == eid
            view = wait_for_view(client, oid, event_id=eid)
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                res = client.get(f"{URLS['orchestrator']}/sagas/{oid}")
                if res.status_code == 200 and res.json()["step"] == "CREATING_DELIVERY":
                    saga = res.json()
                    assert saga["status"] == "RUNNING" and saga["saga_token"] == token
                    break
                time.sleep(0.5)
            else:
                raise RuntimeError("Saga did not reach CREATING_DELIVERY")
            assert view["delivery_status"] == "NOT_STARTED"
            print("HTTP 200 with creation event_id while Saga is RUNNING:", view)
            waiting = query(client, oid, saga_token=token)
            assert waiting.status_code == 409 and waiting.json()["detail"]["saga_outcome_pending"], waiting.text
            with open(TOKEN_FILE, "w") as f:
                json.dump({"order_id": oid, "event_id": eid, "saga_token": token}, f)
            with open(LAST_ORDER, "w") as f:
                f.write(oid)
            return

        with open(TOKEN_FILE) as f:
            data = json.load(f)
        oid, eid = data["order_id"], data["event_id"]
        if args.action == "stale":
            # Delivery has restarted, but the bridge is stopped. Saga replies
            # still travel over RabbitMQ independently of the Kafka projection.
            saga = wait_for_saga(client, oid, "COMPLETED")
            token = data["saga_token"]
            assert saga["saga_token"] == token == eid and len(saga["required_event_ids"]) == 7, saga
            single = query(client, oid, event_id=eid)
            assert single.status_code == 200, single.text
            assert single.json()["delivery_status"] == "NOT_STARTED"
            print("Saga COMPLETED; HTTP 200 with creation token:", single.json())
            for params in ({"saga_token": token}, {"event_id": eid, "saga_token": token}):
                stale = query(client, oid, **params)
                assert stale.status_code == 409, stale.text
                detail = stale.json()["detail"]
                assert detail["code"] == "PROJECTION_NOT_READY" and detail["saga_outcome_pending"]
                print("HTTP 409 with Saga token:", detail)
        else:
            view = wait_for_view(client, oid, event_id=eid, saga_token=data["saga_token"])
            assert view["delivery_status"] == "CREATED"
            print("HTTP 200 with the SAME tokens after catch-up:", view)
            comparison(client, oid)


if __name__ == "__main__":
    main()
