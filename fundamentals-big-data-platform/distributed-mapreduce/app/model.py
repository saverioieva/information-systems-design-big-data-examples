"""Pure Map, Combine, partitioning and batch-completion helpers."""
import hashlib
from app.wordcount import map_fn, combine

PARTITIONS = 8


def partition(key, n=PARTITIONS):
    return int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], 'big') % n


def map_output(text, reducers=PARTITIONS):
    buckets = [[] for _ in range(reducers)]
    for key, count in combine(map_fn('', text)):
        buckets[partition(key, reducers)].append([key, count])
    return buckets


def reduce_outputs(outputs, index):
    return dict(combine(pair for output in outputs for pair in output[index]))


def shuffle_records(jid, index, text):
    """One combined record per (job, document, word), keyed by word."""
    buckets = map_output(text)
    records = [(p, word, {'kind': 'pair', 'job': jid, 'index': index,
                          'word': word, 'count': count})
               for p, bucket in enumerate(buckets) for word, count in bucket]
    return records, [len(b) for b in buckets], [sum(v for _, v in b) for b in buckets]


def contribution_id(record):
    # Word is part of the stable logical ID, independent of Kafka offset.
    return f"{record['job']}:{record['index']}:{record['word']}"


def end_records(jid, maps):
    """Emit one end marker per partition, including empty partitions."""
    return [(p, '__end__', {'kind': 'end', 'job': jid, 'partition': p,
                            'expected': sum(row['pairs'][p] for row in maps),
                            'occurrences': sum(row['occurrences'][p] for row in maps)})
            for p in range(PARTITIONS)]


def validate_reduction(marker, unique_pairs, occurrences):
    if (unique_pairs != marker['expected'] or occurrences != marker['occurrences']):
        raise RuntimeError(f"Incomplete partition {marker['partition']}: "
                           f"pairs {unique_pairs}/{marker['expected']}, "
                           f"occurrences {occurrences}/{marker['occurrences']}")


def reduce_partition(rows):
    """Sum durable, unique contributions in the Python reducer process."""
    from collections import Counter
    counts = Counter()
    unique_pairs = 0
    for row in rows:
        counts[row['word']] += row['count']
        unique_pairs += 1
    return dict(sorted(counts.items())), unique_pairs
