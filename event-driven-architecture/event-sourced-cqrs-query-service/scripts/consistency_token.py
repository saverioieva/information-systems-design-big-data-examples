"""Demonstrate exact-event consistency with the Query API still online."""
import argparse
import json
import time
import httpx
from scripts.demo import URLS
from scripts.compare import QUERY, LAST_ORDER, wait_for_saga, comparison

TOKEN_FILE = "/shared/consistency-token.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["stale", "ready"])
    args = parser.parse_args()
    with httpx.Client(timeout=6) as client:
        if args.action == "stale":
            response = client.post(URLS["order"] + "/orders", json={
                "consumer_id": "consumer-101", "restaurant_id": "restaurant-4",
                "items": [{"menu_item_id": "pizza", "name": "Pizza", "price": 18, "quantity": 1}]})
            response.raise_for_status()
            data = response.json()
            oid, token = data["order_id"], data["event_id"]
            print("Command response:", data)
            with open(TOKEN_FILE, "w") as f:
                json.dump({"order_id": oid, "event_id": token}, f)
            with open(LAST_ORDER, "w") as f:
                f.write(oid)
            response = client.get(f"{QUERY}/find-order/{oid}/cqrs", params={"event_id": token})
            assert response.status_code == 409, response.text
            assert response.json()["detail"]["code"] == "PROJECTION_NOT_READY"
            print("HTTP 409:", response.json())
        else:
            with open(TOKEN_FILE) as f:
                data = json.load(f)
            oid, token = data["order_id"], data["event_id"]
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                response = client.get(f"{QUERY}/find-order/{oid}/cqrs", params={"event_id": token})
                if response.status_code == 200:
                    print("HTTP 200 with the SAME token:", response.json())
                    break
                assert response.status_code == 409, response.text
                time.sleep(0.5)
            else:
                raise RuntimeError("Projection did not incorporate the requested event")
            wait_for_saga(client, oid, "COMPLETED")
            comparison(client, oid)


if __name__ == "__main__":
    main()
