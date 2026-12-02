"""Lab-only command; run while the Kafka history consumer is stopped."""
from app.query.read_model import QueryStore

store = QueryStore()
try:
    store.ensure_schema()
    store.reset()
    print("Cleared live view, metadata and local snapshots; source Event Stores untouched")
finally:
    store.client.close()
