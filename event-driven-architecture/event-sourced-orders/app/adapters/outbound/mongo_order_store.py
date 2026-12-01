"""Bounded MongoDB Event Store for the same eventsourcing Order aggregate.

One document is the atomic boundary: version check, append and snapshot.
No broker, notification log or cross-document transactions are implemented.
"""
import json
import os
from uuid import UUID

from eventsourcing.domain import Snapshot
from eventsourcing.persistence import (
    JSONTranscoder, Mapper, StoredEvent, UUIDAsHex, DecimalAsStr, DatetimeAsISO,
)
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError

from app.adapters.outbound.transcoding import OrderLineItemAsDict
from app.application.errors import ConcurrencyError, OrderNotFound
from app.domain.models import Order


class MongoOrderStore:
    def __init__(self, collection=None):
        self.client = None
        if collection is None:
            self.client = MongoClient(os.getenv('MONGO_URI', 'mongodb://mongo:27017/'),
                                      serverSelectionTimeoutMS=5000, w='majority')
            self.client.admin.command('ping')
            collection = self.client[os.getenv('MONGO_DB', 'orders_es')]['order_streams']
        self.collection = collection
        transcoder = JSONTranscoder()
        for codec in (UUIDAsHex(), DecimalAsStr(), DatetimeAsISO(), OrderLineItemAsDict()):
            transcoder.register(codec)
        self.mapper = Mapper(transcoder=transcoder)

    def close(self):
        if self.client is not None:
            self.client.close()

    def _encode(self, event):
        stored = self.mapper.to_stored_event(event)
        return {'version': stored.originator_version, 'topic': stored.topic,
                'state': json.loads(stored.state)}

    def _decode(self, order_id, record):
        return self.mapper.to_domain_event(StoredEvent(
            originator_id=order_id, originator_version=record['version'],
            topic=record['topic'], state=json.dumps(record['state']).encode('utf-8')))

    def _load(self, order_id, version=None):
        doc = self.collection.find_one({'_id': str(order_id)})
        if doc is None or (version is not None and not 1 <= version <= doc['version']):
            raise OrderNotFound(order_id)
        target = doc['version'] if version is None else version
        eligible = [s for s in doc['snapshots'] if s['version'] <= target]
        order = None
        start = 0
        if eligible:
            snapshot = max(eligible, key=lambda s: s['version'])
            order = self._decode(order_id, snapshot).mutate(None)
            start = snapshot['version']
        for record in doc['events']:
            if start < record['version'] <= target:
                order = self._decode(order_id, record).mutate(order)
        if order is None or order.version != target:
            raise RuntimeError('Invalid event stream or snapshot')
        return order

    def get_order(self, order_id):
        return self._load(order_id)

    def get_order_version(self, order_id, version):
        return self._load(order_id, version)

    def create_order(self, consumer_id, restaurant_id, items):
        order = Order(consumer_id=consumer_id, restaurant_id=restaurant_id, items=items,
                      aggregate_schema_version=Order.AGGREGATE_SCHEMA_VERSION,
                      event_schema_version=Order.EVENT_SCHEMA_VERSION)
        events = [self._encode(e) for e in order.collect_events()]
        try:
            self.collection.insert_one({'_id': str(order.id), 'version': order.version,
                                        'events': events, 'snapshots': [],
                                        'processedMessageIds': []})
        except DuplicateKeyError as exc:
            raise ConcurrencyError('Order stream already exists') from exc
        return order.id

    def _append(self, order, base_version):
        pending = order.collect_events()
        if not pending:
            return
        versions = [e.originator_version for e in pending]
        if versions != list(range(base_version + 1, order.version + 1)):
            raise RuntimeError('Non-contiguous append')
        update = {'$set': {'version': order.version},
                  '$push': {'events': {'$each': [self._encode(e) for e in pending]}}}
        # Every public command in this lab creates one event. The snapshot is
        # derived from the exact aggregate version being appended.
        if order.version % 2 == 0:
            update['$push']['snapshots'] = self._encode(Snapshot.take(order))
        ids = [e.message_id for e in pending if getattr(e, 'message_id', None)]
        if ids:
            update['$addToSet'] = {'processedMessageIds': {'$each': ids}}
        result = self.collection.update_one(
            {'_id': str(order.id), 'version': base_version}, update)
        if result.matched_count != 1:
            raise ConcurrencyError('Optimistic locking failed')

    def _change(self, order_id, expected_version, operation):
        order = self._load(order_id)
        base = order.version
        if expected_version is not None and base != expected_version:
            raise ConcurrencyError(f'Version mismatch: expected {expected_version}, found {base}')
        operation(order)
        self._append(order, base)

    def add_item_to_order(self, order_id, menu_item_id, name, price, quantity,
                          expected_version=None, message_id=None):
        args = (menu_item_id, name, price, quantity)
        if message_id is None:
            return self._change(order_id, expected_version, lambda order: order.add_item_to_order(*args))
        order = self._load(order_id)
        if order.has_item_message(message_id, *args):
            return
        try:
            def apply(aggregate):
                if not aggregate.has_item_message(message_id, *args):
                    aggregate.add_item_from_message(message_id, *args)
            self._change(order_id, expected_version, apply)
        except ConcurrencyError:
            # A concurrent delivery of the same message may have won the CAS.
            if not self._load(order_id).has_item_message(message_id, *args):
                raise

    def approve_order(self, order_id, expected_version=None):
        self._change(order_id, expected_version, lambda order: order.approve())

    def cancel_order(self, order_id, expected_version=None):
        self._change(order_id, expected_version, lambda order: order.cancel())
