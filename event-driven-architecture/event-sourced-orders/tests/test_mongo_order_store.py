"""Offline test of the adapter logic (not a MongoDB atomicity test)."""
from copy import deepcopy
from types import SimpleNamespace
import pytest
from app.adapters.outbound.mongo_order_store import MongoOrderStore
from app.application.errors import ConcurrencyError, OrderNotFound


class FakeCollection:
    def __init__(self):
        self.docs = {}

    def insert_one(self, doc):
        self.docs[doc['_id']] = deepcopy(doc)

    def find_one(self, selector):
        return deepcopy(self.docs.get(selector['_id']))

    def update_one(self, selector, update):
        doc = self.docs.get(selector['_id'])
        if doc is None or doc['version'] != selector['version']:
            return SimpleNamespace(matched_count=0)
        doc.update(update['$set'])
        for field, value in update['$push'].items():
            if '$each' in value:
                doc[field].extend(deepcopy(value['$each']))
            else:
                doc[field].append(deepcopy(value))
        for field, value in update.get('$addToSet', {}).items():
            for item in value['$each']:
                if item not in doc[field]:
                    doc[field].append(item)
        return SimpleNamespace(matched_count=1)


def test_mongo_replay_snapshot_and_deduplication():
    store = MongoOrderStore(collection=FakeCollection())
    oid = store.create_order('c', 'r', [{'menu_item_id': 'a', 'name': 'A', 'price': 4, 'quantity': 1}])
    store.add_item_to_order(oid, 'b', 'B', 2, 1, 1, 'm1')
    store.add_item_to_order(oid, 'b', 'B', 2, 1, 1, 'm1')
    assert store.get_order(oid).version == 2
    assert len(store.get_order(oid).line_items) == 2
    assert len(store.get_order_version(oid, 1).line_items) == 1
    with pytest.raises(OrderNotFound):
        store.get_order_version(oid, 3)
    with pytest.raises(ConcurrencyError):
        store.approve_order(oid, 1)
    with pytest.raises(ValueError):
        store.add_item_to_order(oid, 'b', 'B', 2, 2, 1, 'm1')
    store.approve_order(oid, 2)
    assert store.get_order(oid).state == 'APPROVED'
    assert store.get_order(oid).version == 3
    doc = store.collection.docs[str(oid)]
    assert doc['processedMessageIds'] == ['m1']
    assert [s['version'] for s in doc['snapshots']] == [2]
