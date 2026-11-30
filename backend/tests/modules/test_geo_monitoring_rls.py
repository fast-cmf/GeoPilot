"""Exercise actual PostgreSQL row policies without ORM query filtering."""

import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlmodel import Session

from app.core.database import engine
from app.modules.geo_monitoring.infrastructure.models import (
    GEO_TENANT_MODELS,
    GeoMonitorRun,
    GeoPrompt,
)
from app.platform.core.tenancy_models import Tenant


@pytest.mark.usefixtures("db")
def test_geo_rls_and_composite_foreign_keys_under_runtime_role() -> None:
    with Session(engine) as session:
        tenant_a = Tenant(code=f"geo-a-{uuid.uuid4().hex[:12]}", name="GEO A")
        tenant_b = Tenant(code=f"geo-b-{uuid.uuid4().hex[:12]}", name="GEO B")
        session.add_all([tenant_a, tenant_b])
        session.flush()
        connection = session.connection()
        role = connection.execute(text(
            "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user"
        )).one()
        assert tuple(role) == (False, False)
        policies = connection.execute(text(
            "SELECT relname, relrowsecurity, relforcerowsecurity "
            "FROM pg_class JOIN pg_namespace ON pg_namespace.oid = relnamespace "
            "WHERE nspname = 'geo' AND relkind = 'r'"
        )).all()
        assert {tuple(row) for row in policies} == {
            (model.__table__.name, True, True) for model in GEO_TENANT_MODELS
        }

        def scope(tenant_id: uuid.UUID | None) -> None:
            connection.execute(
                text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
                {"tenant_id": str(tenant_id) if tenant_id else ""},
            )

        def insert_graph(tenant_id: uuid.UUID) -> list[uuid.UUID]:
            scope(tenant_id)
            ids = [uuid.uuid4() for _ in GEO_TENANT_MODELS]
            payloads = [
                {
                    "prompt_key": uuid.uuid4(),
                    "version": 1,
                    "text": "Example question",
                    "locale": "zh-CN",
                    "is_active": True,
                },
                {
                    "prompt_version_id": ids[0],
                    "idempotency_key": str(ids[1]),
                    "requested_samples": 1,
                    "surface_id": "mock",
                    "sampling_method": "mock",
                    "status": "queued",
                },
                {
                    "run_id": ids[1],
                    "sample_index": 1,
                    "surface_kind": "model_grounded_api",
                    "surface_id": "mock",
                    "protocol": "mock",
                    "locale": "zh-CN",
                    "sampling_method": "mock",
                    "status": "queued",
                },
                {"sample_id": ids[2], "attempt_no": 1, "cost_status": "unknown"},
                {
                    "sample_id": ids[2],
                    "evidence_kind": "provider_search_result",
                    "source_key": "source-1",
                },
            ]
            for model, row_id, values in zip(
                GEO_TENANT_MODELS, ids, payloads, strict=True
            ):
                connection.execute(model.__table__.insert().values(
                    id=row_id, tenant_id=tenant_id, **values
                ))
            return ids

        try:
            a_ids = insert_graph(tenant_a.id)
            b_ids = insert_graph(tenant_b.id)
            for current, expected in [(tenant_a.id, a_ids), (tenant_b.id, b_ids)]:
                scope(current)
                for model, a_id, b_id, expected_id in zip(
                    GEO_TENANT_MODELS, a_ids, b_ids, expected, strict=True
                ):
                    table = model.__table__
                    visible = connection.execute(
                        select(table.c.id).where(table.c.id.in_([a_id, b_id]))
                    ).scalars().all()
                    assert visible == [expected_id]
                    other_id = b_id if expected_id == a_id else a_id
                    deleted = connection.execute(
                        table.delete().where(table.c.id == other_id)
                    )
                    assert deleted.rowcount == 0

            prompt = GeoPrompt.__table__
            scope(None)
            for model in GEO_TENANT_MODELS:
                table = model.__table__
                assert connection.execute(select(table.c.id)).first() is None
            with pytest.raises(DBAPIError) as exc, connection.begin_nested():
                connection.execute(prompt.insert().values(
                    id=uuid.uuid4(), tenant_id=tenant_a.id, prompt_key=uuid.uuid4(),
                    version=1, text="No scope", locale="zh-CN", is_active=True,
                ))
            assert exc.value.orig.sqlstate == "42501"

            scope(tenant_a.id)
            with pytest.raises(DBAPIError) as exc, connection.begin_nested():
                connection.execute(prompt.insert().values(
                    id=uuid.uuid4(), tenant_id=tenant_b.id, prompt_key=uuid.uuid4(),
                    version=1, text="Wrong tenant", locale="zh-CN", is_active=True,
                ))
            assert exc.value.orig.sqlstate == "42501"

            with pytest.raises(DBAPIError) as exc, connection.begin_nested():
                connection.execute(prompt.update().where(prompt.c.id == a_ids[0]).values(
                    tenant_id=tenant_b.id
                ))
            assert exc.value.orig.sqlstate == "23514"

            run = GeoMonitorRun.__table__
            with pytest.raises(DBAPIError) as exc, connection.begin_nested():
                connection.execute(run.insert().values(
                    id=uuid.uuid4(), tenant_id=tenant_a.id, prompt_version_id=b_ids[0],
                    idempotency_key=str(uuid.uuid4()), requested_samples=1,
                    surface_id="mock", sampling_method="mock", status="queued",
                ))
            assert exc.value.orig.sqlstate == "23503"
        finally:
            session.rollback()
