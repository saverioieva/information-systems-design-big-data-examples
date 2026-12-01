"""Simulate a redelivered AddItem command using the real Order Service API."""
import argparse
from uuid import uuid4
from http_client import request

parser = argparse.ArgumentParser()
parser.add_argument('--backend', choices=('postgres', 'mongo'), required=True)
backend = parser.parse_args().backend
base = f"http://localhost:{8102 if backend == 'postgres' else 8103}/orders"
_, order = request('POST', base, {'consumer_id': 'c-1', 'restaurant_id': 'r-1',
    'line_items': [{'menu_item_id': 'pizza', 'name': 'Pizza', 'price': 8, 'quantity': 1}]},
    expected=(201,), retries=20)
order_id = order['id']
url = f'{base}/{order_id}/items'
print(f'{backend}: order {order_id}')
for version in (1, 2):
    message = {'message_id': str(uuid4()), 'menu_item_id': 'water', 'name': 'Water',
               'price': 2, 'quantity': 1, 'expected_version': version}
    for delivery in ('first', 'duplicate'):
        _, result = request('POST', url, message)
        water = next(i for i in result['line_items'] if i['menu_item_id'] == 'water')
        assert result['row_version'] == version + 1 and water['quantity'] == version
        print(f"{delivery:9} message={message['message_id']} version={result['row_version']} water={water['quantity']}")
print('Four deliveries, two additional events. Inspect the same order in the database GUI.')
