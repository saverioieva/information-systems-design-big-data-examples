import pytest
from app.domain import (CreateDelivery, StartDelivery, CompleteDelivery,
                        process, evolve, integration_message)
from app.query.projection_rules import changes_for


def test_delivery_lifecycle_and_retry():
    events = []
    def execute(command):
        decision = process(command, evolve("delivery", events))
        for kind, payload in decision.events:
            events.append({"type": kind, "data": payload, "version": len(events)+1})
    with pytest.raises(ValueError):
        execute(CompleteDelivery("o1"))
    execute(CreateDelivery("o1"))
    execute(CreateDelivery("o1"))
    with pytest.raises(ValueError):
        execute(CompleteDelivery("o1"))
    execute(StartDelivery("o1"))
    execute(StartDelivery("o1"))
    execute(CompleteDelivery("o1"))
    execute(CompleteDelivery("o1"))
    assert len(events) == 3
    assert evolve("delivery", events)["status"] == "COMPLETED"
    projection = {}
    for i, ev in enumerate(events):
        msg = integration_message("delivery", ev["type"], "o1", ev["version"], str(i), ev["data"])
        projection.update(changes_for(msg["type"], msg["data"]))
    assert projection == {"delivery_status": "COMPLETED"}
