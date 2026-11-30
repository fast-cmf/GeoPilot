from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app import crud
from app.core.config import settings
from app.models import OutboxEvent, User, UserCreate
from tests.utils.utils import random_email, random_lower_string


def test_deleting_user_archives_identity_and_emits_event(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    user = crud.create_user(
        session=db,
        user_create=UserCreate(
            email=random_email(), password=f"pA{random_lower_string()}123!"
        ),
    )
    try:
        response = client.delete(
            f"{settings.API_V1_STR}/users/{user.id}",
            headers=superuser_token_headers,
        )
        assert response.status_code == 204
        db.expire_all()
        archived_user = db.get(User, user.id)
        assert archived_user is not None
        assert not archived_user.is_active
        assert archived_user.archived_at is not None
        event = db.exec(
            select(OutboxEvent).where(
                OutboxEvent.event_type == "platform.user.archived",
                OutboxEvent.aggregate_id == str(user.id),
            )
        ).first()
        assert event is not None
    finally:
        db.delete(user)
        db.commit()
