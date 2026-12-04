import hashlib
from app.wordcount import map_fn, combine

def partition(key, n):
    return int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], 'big') % n

def map_output(text, reducers):
    buckets=[[] for _ in range(reducers)]
    for key,count in combine(map_fn('',text)):
        buckets[partition(key,reducers)].append([key,count])
    return buckets

def reduce_outputs(outputs, index):
    return dict(combine(pair for output in outputs for pair in output[index]))
