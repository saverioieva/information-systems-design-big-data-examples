"""Identical HTTP contract, run independently against both real databases."""
from uuid import uuid4
from fastapi.testclient import TestClient
from app.main import app


def test_event_stream_lifecycle_and_idempotency():
    client = TestClient(app)
    payload = {'consumer_id': 'contract', 'restaurant_id': 'r1', 'line_items': [
        {'menu_item_id': 'pizza', 'name': 'Pizza', 'price': 8, 'quantity': 1}]}
    response = client.post('/orders', json=payload)
    assert response.status_code == 201, response.text
    created = response.json()
    url = f"/orders/{created['id']}"
    assert created['row_version'] == 1
    message = {'menu_item_id': 'water', 'name': 'Water', 'price': 2, 'quantity': 1,
               'expected_version': 1, 'message_id': str(uuid4())}
    response = client.post(url + '/items', json=message)
    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated['row_version'] == 2
    assert client.post(url + '/items', json=message).json() == updated
    assert client.post(url + '/items', json={**message, 'quantity': 2}).status_code == 400
    assert client.post(url + '/items', json={**message, 'message_id': str(uuid4())}).status_code == 409
    assert client.get(url + '/versions/1').json() == created
    assert client.get(url + '/versions/2').json() == updated
    assert client.get(url + '/versions/3').status_code == 404
    assert client.get(url + '/versions/0').status_code == 404
    assert client.post(url + '/approve', json={'expected_version': 1}).status_code == 409
    response = client.post(url + '/approve', json={'expected_version': 2})
    assert response.status_code == 200, response.text
    assert response.json()['state'] == 'APPROVED'
    assert response.json()['row_version'] == 3
    assert client.post(url + '/items', json=message).json()['row_version'] == 3
    response = client.post(url + '/cancel', json={'expected_version': 3})
    assert response.status_code == 200, response.text
    assert response.json()['row_version'] == 4
    assert response.json()['state'] == 'CANCELLED'
