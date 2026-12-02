import pytest

from app.query.projection_rules import changes_for


def test_query_projections_from_three_independent_services():
    projection = {}
    for kind, payload in [
        ("integration.order.created", {"consumer_id": "c", "restaurant_id": "r", "total": 18}),
        ("integration.accounting.authorized", {"order_id": "1", "amount": 18}),
        ("integration.kitchen.approved", {"order_id": "1", "restaurant_id": "r"}),
        ("integration.order.approved", {"order_id": "1"}),
    ]:
        projection.update(changes_for(kind, payload))
    assert projection == {"consumer_id": "c", "restaurant_id": "r", "total": 18,
                          "order_status": "APPROVED", "payment_status": "AUTHORIZED",
                          "kitchen_status": "APPROVED"}


def test_compensation_updates_original_read_model():
    projection = {}
    for kind in ("integration.accounting.validated", "integration.kitchen.created",
                 "integration.accounting.declined", "integration.kitchen.rejected", "integration.order.cancelled"):
        projection.update(changes_for(kind, {}))
    assert projection["payment_status"] == "DECLINED"
    assert projection["kitchen_status"] == "REJECTED"
    assert projection["order_status"] == "CANCELLED"


def test_unknown_events_fail_loudly():
    with pytest.raises(ValueError):
        changes_for("integration.unexpected", {})


def test_every_published_domain_event_has_a_projection_rule():
    from app.domain import INTEGRATION_EVENTS
    for route in INTEGRATION_EVENTS.values():
        assert changes_for(route, {"consumer_id":"c", "restaurant_id":"r", "total":20})


def test_optional_consistency_tokens_require_all_requested_events():
    from app.query.projection_rules import require_events, ProjectionNotReady
    outcome = {"saga_token": "create", "status": "COMPLETED",
               "required_event_ids": ["create", "approve", "delivery"]}
    require_events([])
    require_events(["create"], event_id="create")
    with pytest.raises(ProjectionNotReady) as exc:
        require_events(["create", "approve", "delivery"], saga_token="create")
    assert exc.value.saga_outcome_pending
    with pytest.raises(ProjectionNotReady) as exc:
        require_events(["create"], saga_token="create", saga_outcome=outcome)
    assert not exc.value.saga_outcome_pending
    assert exc.value.missing_event_ids == ["approve", "delivery"]
    require_events(["create", "approve", "delivery"], saga_token="create", saga_outcome=outcome)
    with pytest.raises(ProjectionNotReady) as exc:
        require_events(["create", "approve", "delivery"], "start", "create", outcome)
    assert exc.value.missing_event_ids == ["start"]
    require_events(["create", "approve", "delivery", "start"], "start", "create", outcome)
    with pytest.raises(ProjectionNotReady) as exc:
        require_events(["create", "approve", "delivery"], saga_token="other", saga_outcome=outcome)
    assert exc.value.saga_outcome_pending
