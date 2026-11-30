import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import MetaData
from sqlmodel import Field, Session, SQLModel, select

from app.core.database import engine
from app.modules.contracts import MigrationSpec, ModuleDefinition, TenantOwned
from app.modules.registry import configure_tenant_owned_models
from app.platform.tenant_uow import (
    PlatformTenantScopeError,
    PlatformTenantUnitOfWork,
    get_tenant_scoped_models,
    register_tenant_owned_models,
)


class TenantOwnedTestBase(SQLModel):
    metadata = MetaData()


class TenantOwnedTestRow(TenantOwnedTestBase, TenantOwned, table=True):
    __tablename__ = "test_tenant_owned_scope_rows"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    tenant_id: uuid.UUID = Field(index=True)


class FirstTenantModel(TenantOwned):
    __table__ = SimpleNamespace(columns={"tenant_id": object()})


class SecondTenantModel(TenantOwned):
    __table__ = SimpleNamespace(columns={"tenant_id": object()})


@pytest.fixture(autouse=True)
def reset_registered_tenant_models():
    register_tenant_owned_models(())
    yield
    register_tenant_owned_models(())


def module_definition(
    *, code: str, tenant_owned_models: tuple[type[TenantOwned], ...]
) -> ModuleDefinition:
    return ModuleDefinition(
        code=code,
        version="1.0.0",
        dependencies=("platform",),
        routers=(),
        api_prefix=f"/api/v1/{code}",
        permission_prefix=code,
        migration=MigrationSpec(namespace=code, schema=code),
        tenant_owned_models=tenant_owned_models,
    )


def test_tenant_model_registry_deduplicates_and_replaces_enabled_models() -> None:
    register_tenant_owned_models((FirstTenantModel, FirstTenantModel))

    registered = get_tenant_scoped_models()
    assert registered.count(FirstTenantModel) == 1

    register_tenant_owned_models((SecondTenantModel,))
    registered = get_tenant_scoped_models()
    assert FirstTenantModel not in registered
    assert registered.count(SecondTenantModel) == 1


def test_tenant_model_registry_rejects_models_without_marker() -> None:
    class UnmarkedModel:
        __table__ = SimpleNamespace(columns={"tenant_id": object()})

    with pytest.raises(TypeError, match="inherit TenantOwned"):
        register_tenant_owned_models((UnmarkedModel,))  # type: ignore[arg-type]


def test_tenant_model_registry_rejects_models_without_tenant_column() -> None:
    class MissingTenantColumn(TenantOwned):
        __table__ = SimpleNamespace(columns={})

    with pytest.raises(ValueError, match="tenant_id column"):
        register_tenant_owned_models((MissingTenantColumn,))


def test_composition_root_registers_only_enabled_module_models() -> None:
    enabled = module_definition(
        code="geo_monitoring",
        tenant_owned_models=(FirstTenantModel, SecondTenantModel),
    )
    configure_tenant_owned_models((enabled,))

    registered = get_tenant_scoped_models()
    assert FirstTenantModel in registered
    assert SecondTenantModel in registered

    configure_tenant_owned_models(())
    registered = get_tenant_scoped_models()
    assert FirstTenantModel not in registered
    assert SecondTenantModel not in registered


@pytest.fixture
def tenant_owned_test_table():
    TenantOwnedTestBase.metadata.create_all(engine)
    register_tenant_owned_models((TenantOwnedTestRow,))
    yield
    register_tenant_owned_models(())
    TenantOwnedTestBase.metadata.drop_all(engine)


@pytest.mark.usefixtures("tenant_owned_test_table")
def test_registered_tenant_model_enforces_query_and_write_scope() -> None:
    tenant_a = uuid.uuid4()
    tenant_b = uuid.uuid4()
    row = TenantOwnedTestRow(tenant_id=tenant_b)
    row_id = row.id

    with Session(engine) as session:
        with PlatformTenantUnitOfWork(session, tenant_b, privileged=True):
            session.add(row)
            session.commit()

        with PlatformTenantUnitOfWork(session, tenant_a):
            assert session.exec(select(TenantOwnedTestRow)).all() == []

            session.add(TenantOwnedTestRow(tenant_id=tenant_b))
            with pytest.raises(PlatformTenantScopeError, match="does not match"):
                session.flush()
            session.rollback()

        with PlatformTenantUnitOfWork(session, tenant_b):
            persisted = session.get(TenantOwnedTestRow, row_id)
            assert persisted is not None
            persisted.tenant_id = tenant_a
            with pytest.raises(PlatformTenantScopeError, match="is immutable"):
                session.flush()
            session.rollback()

            persisted = session.get(TenantOwnedTestRow, row_id)
            assert persisted is not None
            assert persisted.tenant_id == tenant_b
