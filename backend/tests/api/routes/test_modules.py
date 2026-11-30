from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.clock import get_datetime_utc
from app.core.config import settings
from app.models import (
    ModuleRegistry,
    ModuleStateAudit,
    OutboxEvent,
    OutboxEventStatus,
    Tenant,
)


def test_platform_module_cannot_be_disabled_or_entitlement_managed(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    tenant = db.exec(select(Tenant).where(Tenant.code == "default")).one()

    disabled = client.patch(
        f"{settings.API_V1_STR}/platform/modules/platform",
        headers=superuser_token_headers,
        json={"desired_state": "disabled", "reason": "must fail"},
    )
    assert disabled.status_code == 400
    assert disabled.json()["code"] == "PLATFORM_MODULE_REQUIRED"

    entitlement = client.put(
        f"{settings.API_V1_STR}/platform/modules/plans/{tenant.plan_id}/platform",
        headers=superuser_token_headers,
        json={"is_enabled": False},
    )
    assert entitlement.status_code == 400
    assert entitlement.json()["code"] == "PLATFORM_MODULE_REQUIRED"


def test_dead_letter_events_can_be_listed_and_requeued(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    event = OutboxEvent(
        module_code="platform",
        event_type="test.dead-letter.v1",
        event_version=1,
        aggregate_id="test-event",
        payload="{}",
        occurred_at=get_datetime_utc(),
        available_at=get_datetime_utc(),
        status=OutboxEventStatus.DEAD_LETTER,
        dead_lettered_at=get_datetime_utc(),
    )
    db.add(event)
    db.commit()
    try:
        listed = client.get(
            f"{settings.API_V1_STR}/platform/modules/events/dead-letter",
            headers=superuser_token_headers,
        )
        assert listed.status_code == 200
        assert str(event.id) in {entry["id"] for entry in listed.json()}

        retried = client.post(
            f"{settings.API_V1_STR}/platform/modules/events/{event.id}/retry",
            headers=superuser_token_headers,
        )
        assert retried.status_code == 200
        db.refresh(event)
        assert event.status == OutboxEventStatus.PENDING
        assert event.attempts == 0
    finally:
        db.delete(event)
        db.commit()
