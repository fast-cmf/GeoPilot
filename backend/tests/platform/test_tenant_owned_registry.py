import uuid

import pytest
from sqlalchemy import delete
from sqlalchemy.orm import registry
from sqlmodel import Session, select

from app.core.database import engine
from app.modules.contracts import MigrationSpec, ModuleDefinition, TenantOwned
from app.modules.registry import configure_tenant_owned_models
from app.platform.core.tenancy_models import Tenant
from app.platform.infra.file_models import FileAsset
from app.platform.tenant_uow import (
    PlatformTenantScopeError,
    PlatformTenantUnitOfWork,
    get_tenant_scoped_models,
    register_tenant_owned_models,
)


class _TableWithTenant:
    columns = {"tenant_id": object()}


class _TableWithoutTenant:
    columns: dict[str, object] = {}


_test_mapper_registry = registry()


class TenantOwnedFileAsset(TenantOwned):
    pass


_test_mapper_registry.map_imperatively(TenantOwnedFileAsset, FileAsset.__table__)


class FirstTenantModel(TenantOwned):
    __table__ = _TableWithTenant


class SecondTenantModel(TenantOwned):
    __table__ = _TableWithTenant


@pytest.fixture(autouse=True)
def reset_registered_tenant_models():
    original = tuple(
        model for model in get_tenant_scoped_models() if issubclass(model, TenantOwned)
    )
    register_tenant_owned_models(())
    yield
    register_tenant_owned_models(original)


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
        __table__ = _TableWithTenant

    with pytest.raises(TypeError, match="inherit TenantOwned"):
        register_tenant_owned_models((UnmarkedModel,))  # type: ignore[arg-type]


def test_tenant_model_registry_rejects_models_without_tenant_column() -> None:
    class MissingTenantColumn(TenantOwned):
        __table__ = _TableWithoutTenant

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
def tenant_owned_model_registered():
    register_tenant_owned_models((TenantOwnedFileAsset,))
    yield
    register_tenant_owned_models(())


@pytest.mark.usefixtures("tenant_owned_model_registered")
def test_registered_tenant_model_enforces_query_and_write_scope() -> None:
    with Session(engine) as session:
        default_tenant = session.exec(
            select(Tenant).where(Tenant.code == "default")
        ).one()
        other_tenant = Tenant(
            code=f"tenant-owned-{uuid.uuid4().hex[:12]}",
            name="Tenant-owned registry test",
        )
        session.add(other_tenant)
        session.commit()
        tenant_a = default_tenant.id
        tenant_b = other_tenant.id
        row_id = uuid.uuid4()

        try:
            with PlatformTenantUnitOfWork(session, tenant_b, privileged=True):
                session.add(
                    TenantOwnedFileAsset(
                        id=row_id,
                        tenant_id=tenant_b,
                        original_name="tenant-owned.txt",
                        stored_name=f"{row_id}.txt",
                        size=1,
                        sha256=uuid.uuid4().hex * 2,
                        storage_path=f"tenants/{tenant_b}/{row_id}.txt",
                    )
                )
                session.commit()

            with PlatformTenantUnitOfWork(session, tenant_a):
                # The default tenant may already have files from other tests.
                # Check ownership and absence of the specific foreign row instead
                # of assuming an empty shared database.
                visible = session.exec(select(TenantOwnedFileAsset)).all()
                assert all(asset.tenant_id == tenant_a for asset in visible)
                assert row_id not in {asset.id for asset in visible}

                session.add(
                    TenantOwnedFileAsset(
                        id=uuid.uuid4(),
                        tenant_id=tenant_b,
                        original_name="wrong-tenant.txt",
                        stored_name="wrong-tenant.txt",
                        size=1,
                        sha256=uuid.uuid4().hex * 2,
                        storage_path="tenants/wrong/wrong-tenant.txt",
                    )
                )
                with pytest.raises(PlatformTenantScopeError, match="does not match"):
                    session.flush()
                session.rollback()

            with PlatformTenantUnitOfWork(session, tenant_b):
                # Positive control: the same query must expose the row to its owner.
                visible = session.exec(select(TenantOwnedFileAsset)).all()
                assert all(asset.tenant_id == tenant_b for asset in visible)
                assert row_id in {asset.id for asset in visible}

                persisted = session.get(TenantOwnedFileAsset, row_id)
                assert persisted is not None
                persisted.tenant_id = tenant_a
                with pytest.raises(PlatformTenantScopeError, match="is immutable"):
                    session.flush()
                session.rollback()

                persisted = session.get(TenantOwnedFileAsset, row_id)
                assert persisted is not None
                assert persisted.tenant_id == tenant_b

                session.exec(
                    delete(TenantOwnedFileAsset).where(
                        TenantOwnedFileAsset.id == row_id
                    )
                )
                session.commit()
        finally:
            session.rollback()
            with PlatformTenantUnitOfWork(session, tenant_b, privileged=True):
                session.exec(
                    delete(TenantOwnedFileAsset).where(
                        TenantOwnedFileAsset.tenant_id == tenant_b
                    )
                )
                session.commit()
            session.delete(other_tenant)
            session.commit()
