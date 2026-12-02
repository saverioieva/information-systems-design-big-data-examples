"""Offline projection checkpoint tool. Run only with History stopped.

A checkpoint contains query-side aggregate snapshots plus next Kafka offsets.
MongoDB remains derived. No source event is deleted or modified.
"""
from __future__ import annotations

import argparse
import os
from confluent_kafka import Consumer, TopicPartition
from app.query.read_model import QueryStore


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["save", "restore"])
    args = parser.parse_args()
    topic = os.getenv("KAFKA_TOPIC", "orders.integration")
    group = os.getenv("KAFKA_GROUP_ID", "order-history-view")
    consumer = Consumer({"bootstrap.servers": os.getenv("KAFKA_BOOTSTRAP", "kafka:19092"),
                         "group.id": group, "enable.auto.commit": False,
                         "enable.auto.offset.store": False, "auto.offset.reset": "error"})
    store = QueryStore()
    store.ensure_schema()
    try:
        metadata = consumer.list_topics(topic, timeout=10).topics[topic]
        if metadata.error is not None:
            raise RuntimeError(str(metadata.error))
        partitions = [TopicPartition(topic, p) for p in sorted(metadata.partitions)]
        bounds = {str(p.partition): consumer.get_watermark_offsets(p, timeout=10)
                  for p in partitions}
        if args.action == "save":
            offsets = {}
            for p in consumer.committed(partitions, timeout=10):
                low, high = bounds[str(p.partition)]
                if p.error is not None:
                    raise RuntimeError(str(p.error))
                # No commit yet: zero is safe only when history begins at zero.
                offset = p.offset if p.offset >= 0 else 0
                if not low <= offset <= high:
                    raise RuntimeError(f"Partition {p.partition}: committed offset unavailable")
                offsets[str(p.partition)] = offset
            manifest = store.save_checkpoint(topic, offsets)
            print(f"Saved {manifest['orders']} orders; resume at offsets {offsets}")
        else:
            manifest = store.active_checkpoint()
            offsets = manifest["offsets"]
            if manifest["topic"] != topic or set(offsets) != set(bounds):
                raise RuntimeError("Checkpoint topic/partitions do not match Kafka")
            for partition, offset in offsets.items():
                low, high = bounds[partition]
                if not low <= offset <= high:
                    raise RuntimeError(f"Partition {partition}: required offset {offset} no longer retained")
            # Validate the checkpoint before clearing MongoDB. History is stopped;
            # in case of failure leave it stopped and rerun restore or full replay.
            count = store.restore_checkpoint(manifest)
            targets = [TopicPartition(topic, int(p), offset) for p, offset in offsets.items()]
            consumer.assign(targets)
            committed = consumer.commit(offsets=targets, asynchronous=False)
            if any(p.error is not None for p in committed):
                raise RuntimeError(f"Offset commit failed: {committed}")
            actual = {str(p.partition): p.offset for p in consumer.committed(partitions, timeout=10)}
            if actual != offsets:
                raise RuntimeError(f"Offset verification failed: {actual} != {offsets}")
            print(f"Restored {count} orders from local snapshots; Kafka tail starts at {offsets}")
    finally:
        consumer.close()
        store.client.close()


if __name__ == "__main__":
    main()
