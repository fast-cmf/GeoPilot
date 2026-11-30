from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, delete, select

from app.core.config import settings
from app.core.database import engine
from app.main import app
from app.models import (
    DictionaryItem,
    DictionaryType,
    EventDelivery,
    InboxReceipt,
    OutboxEvent,
    User,
)
from app.platform.bootstrap import init_db
from tests.utils.user import authentication_token_from_email
from tests.utils.utils import get_superuser_token_headers


@pytest.fixture(scope="session", autouse=True)
def disable_slider_captcha() -> Generator[None]:
    original = settings.LOGIN_SLIDER_CAPTCHA_ENABLED
    settings.LOGIN_SLIDER_CAPTCHA_ENABLED = False
    yield
    settings.LOGIN_SLIDER_CAPTCHA_ENABLED = original


def cleanup_test_dictionaries(session: Session) -> None:
    test_types = session.exec(
        select(DictionaryType).where(DictionaryType.name == "测试字典")
    ).all()
    for type_ in test_types:
        items = session.exec(
            select(DictionaryItem).where(DictionaryItem.type_id == type_.id)
        ).all()
        for item in items:
            session.delete(item)
        session.delete(type_)
    session.commit()


@pytest.fixture(scope="session")
def db() -> Generator[Session]:
    with Session(engine) as session:
        init_db(session)
        cleanup_test_dictionaries(session)
        session.execute(delete(EventDelivery))
        session.execute(delete(InboxReceipt))
        session.execute(delete(OutboxEvent))
        session.commit()
        yield session
        cleanup_test_dictionaries(session)
        session.execute(delete(EventDelivery))
        session.execute(delete(InboxReceipt))
        session.execute(delete(OutboxEvent))
        statement = delete(User).where(User.email != settings.FIRST_SUPERUSER)
        session.execute(statement)
        session.commit()


@pytest.fixture(autouse=True)
def rollback_failed_test_transaction(request: pytest.FixtureRequest) -> Generator[None]:
    """Do not let a failed test poison the shared integration session."""
    yield
    if "db" in request.fixturenames:
        session = request.getfixturevalue("db")
        if not session.is_active:
            session.rollback()


@pytest.fixture(scope="module")
def client(db: Session) -> Generator[TestClient]:
    _ = db  # Ensure database initialization precedes application lifespan startup.
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def superuser_token_headers(client: TestClient) -> dict[str, str]:
    return get_superuser_token_headers(client)


@pytest.fixture(scope="module")
def normal_user_token_headers(client: TestClient, db: Session) -> dict[str, str]:
    return authentication_token_from_email(
        client=client, email=settings.EMAIL_TEST_USER, db=db
    )
