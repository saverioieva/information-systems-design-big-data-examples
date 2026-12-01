"""Real MongoDB storage, snapshot replay and write races."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from app.adapters.outbound.mongo_order_store import MongoOrderStore
from app.application.errors import ConcurrencyError


def test_snapshot_and_conflicting_appends():
    store = MongoOrderStore()
    try:
        oid = store.create_order('c', 'r', [{'menu_item_id': 'a', 'name': 'A', 'price': 4, 'quantity': 1}])
        first = store.get_order(oid)
        second = store.get_order(oid)
        first.add_item_to_order('b', 'B', 5, 1)
        second.add_item_to_order('c', 'C', 6, 1)
        barrier = Barrier(2)
        def save(order):
            barrier.wait(timeout=10)
            try:
                store._append(order, 1)
                return True
            except ConcurrencyError:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(save, [first, second])) == [False, True]
        doc = store.collection.find_one({'_id': str(oid)})
        assert doc['version'] == 2
        assert [e['version'] for e in doc['events']] == [1, 2]
        assert [s['version'] for s in doc['snapshots']] == [2]
        assert len(store.get_order_version(oid, 1).line_items) == 1
        assert len(store.get_order(oid).line_items) == 2
        store.approve_order(oid, 2)
        # New adapter instance proves persistence is independent of process memory.
        reopened = MongoOrderStore()
        try:
            assert reopened.get_order(oid).state == 'APPROVED'
            assert reopened.get_order(oid).version == 3
        finally:
            reopened.close()
    finally:
        store.close()


def test_concurrent_duplicate_messages():
    store = MongoOrderStore()
    try:
        oid = store.create_order('c', 'r', [{'menu_item_id': 'a', 'name': 'A', 'price': 4, 'quantity': 1}])
        barrier = Barrier(2)
        def send(_):
            barrier.wait(timeout=10)
            store.add_item_to_order(oid, 'b', 'B', 5, 1, 1, 'm1')
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(send, [0, 1]))
        doc = store.collection.find_one({'_id': str(oid)})
        assert doc['version'] == 2
        assert doc['processedMessageIds'] == ['m1']
        assert len(doc['events']) == 2
        assert store.get_order(oid).has_item_message('m1', 'b', 'B', 5, 1)
    finally:
        store.close()
