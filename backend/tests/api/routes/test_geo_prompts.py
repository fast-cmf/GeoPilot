import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session, delete, select

from app.core.cache import CacheNamespace, redis_cache
from app.core.config import settings
from app.modules.geo_monitoring.application.prompts import GeoPromptService
from app.modules.geo_monitoring.infrastructure.models import GeoPrompt
from app.modules.geo_monitoring.infrastructure.repository import GeoPromptRepository
from app.modules.geo_monitoring.permissions import PERMISSIONS
from app.platform.core.authorization_models import Menu, Role, RoleMenu
from app.platform.core.runtime_models import (
    ModuleDesiredState,
    ModuleObservedState,
    ModuleRegistry,
    TenantPlanModule,
)
from app.platform.core.tenancy_models import Tenant
from app.platform.tenant_uow import PlatformTenantUnitOfWork


def enable_geo_for_default_tenant(session: Session) -> tuple[Tenant, bool | None]:
    tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
    registry = session.get(ModuleRegistry, "geo_monitoring")
    assert registry is not None
    assert registry.desired_state == ModuleDesiredState.ENABLED
    assert registry.observed_state == ModuleObservedState.READY

    entitlement = session.get(TenantPlanModule, (tenant.plan_id, "geo_monitoring"))
    previous_entitlement = entitlement.is_enabled if entitlement is not None else None
    if entitlement is None:
        entitlement = TenantPlanModule(
            plan_id=tenant.plan_id,
            module_code="geo_monitoring",
            is_enabled=True,
        )
    else:
        entitlement.is_enabled = True
    session.add(entitlement)
    session.commit()
    redis_cache.bump_namespace(CacheNamespace.MODULE_ACCESS)
    return tenant, previous_entitlement


def test_geo_prompt_permissions_are_seeded_for_tenant_admin(
    db: Session,
) -> None:
    tenant = db.exec(select(Tenant).where(Tenant.code == "default")).one()
    with PlatformTenantUnitOfWork(db, tenant.id, privileged=True):
        menus = db.exec(
            select(Menu).where(Menu.permission_code.in_(PERMISSIONS))
        ).all()
        assert {menu.permission_code for menu in menus} == set(PERMISSIONS)
        assert all(menu.type == "button" and not menu.is_visible for menu in menus)

        admin = db.exec(
            select(Role).where(
                Role.tenant_id == tenant.id,
                Role.code == "admin",
            )
        ).one()
        assigned = set(
            db.exec(
                select(RoleMenu.menu_id).where(RoleMenu.role_id == admin.id)
            ).all()
        )
        assert {menu.id for menu in menus}.issubset(assigned)


def test_geo_prompt_api_creates_versions_lists_and_deactivates(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
    normal_user_token_headers: dict[str, str],
) -> None:
    tenant, previous_entitlement = enable_geo_for_default_tenant(db)
    prompt_key: uuid.UUID | None = None
    unique_text = f"GeoPilot prompt {uuid.uuid4()}"
    base_url = f"{settings.API_V1_STR}/geo/prompts"

    try:
        created = client.post(
            base_url,
            headers=superuser_token_headers,
            json={"text": f"  {unique_text}  ", "locale": "zh-CN"},
        )
        assert created.status_code == 201, created.text
        first = created.json()
        prompt_key = uuid.UUID(first["prompt_key"])
        assert first["version"] == 1
        assert first["text"] == unique_text
        assert first["is_active"] is True

        listed = client.get(
            base_url,
            headers=superuser_token_headers,
            params={"q": unique_text},
        )
        assert listed.status_code == 200, listed.text
        assert listed.json()["total"] == 1
        assert listed.json()["items"][0]["prompt_key"] == str(prompt_key)

        denied = client.get(base_url, headers=normal_user_token_headers)
        assert denied.status_code == 403

        versioned = client.post(
            f"{base_url}/{prompt_key}/versions",
            headers=superuser_token_headers,
            json={"text": f"{unique_text} revised", "locale": "en-US"},
        )
        assert versioned.status_code == 201, versioned.text
        second = versioned.json()
        assert second["version"] == 2
        assert second["is_active"] is True
        assert second["locale"] == "en-US"

        history = client.get(
            f"{base_url}/{prompt_key}/versions",
            headers=superuser_token_headers,
        )
        assert history.status_code == 200, history.text
        assert [version["version"] for version in history.json()] == [2, 1]
        assert history.json()[0]["is_active"] is True
        assert history.json()[1]["is_active"] is False

        latest = client.get(
            f"{base_url}/{prompt_key}",
            headers=superuser_token_headers,
        )
        assert latest.status_code == 200
        assert latest.json()["version"] == 2

        deactivated = client.delete(
            f"{base_url}/{prompt_key}",
            headers=superuser_token_headers,
        )
        assert deactivated.status_code == 204

        after_deactivation = client.get(
            base_url,
            headers=superuser_token_headers,
            params={"q": unique_text},
        )
        assert after_deactivation.status_code == 200
        assert after_deactivation.json()["total"] == 0

        latest_inactive = client.get(
            f"{base_url}/{prompt_key}",
            headers=superuser_token_headers,
        )
        assert latest_inactive.status_code == 200
        assert latest_inactive.json()["is_active"] is False

        inactive_history = client.get(
            f"{base_url}/{prompt_key}/versions",
            headers=superuser_token_headers,
        )
        assert inactive_history.status_code == 200
        assert all(not version["is_active"] for version in inactive_history.json())
    finally:
        if prompt_key is not None:
            with PlatformTenantUnitOfWork(db, tenant.id, privileged=True):
                db.exec(
                    delete(GeoPrompt).where(
                        GeoPrompt.tenant_id == tenant.id,
                        GeoPrompt.prompt_key == prompt_key,
                    )
                )
                db.commit()
        entitlement = db.get(TenantPlanModule, (tenant.plan_id, "geo_monitoring"))
        if previous_entitlement is None:
            if entitlement is not None:
                db.delete(entitlement)
        elif entitlement is not None:
            entitlement.is_enabled = previous_entitlement
            db.add(entitlement)
        db.commit()
        redis_cache.bump_namespace(CacheNamespace.MODULE_ACCESS)


def test_prompt_repository_cannot_read_or_version_another_tenants_prompt(
    db: Session,
) -> None:
    tenant = db.exec(select(Tenant).where(Tenant.code == "default")).one()
    other_tenant_id = uuid.uuid4()
    prompt_key = uuid.uuid4()
    with PlatformTenantUnitOfWork(db, tenant.id, privileged=True):
        prompt = GeoPrompt(
            tenant_id=tenant.id,
            prompt_key=prompt_key,
            version=1,
            text="Tenant-owned prompt",
            locale="en-US",
            is_active=True,
        )
        db.add(prompt)
        db.commit()
        repository = GeoPromptRepository(db)
        assert repository.get_latest(
            tenant_id=other_tenant_id,
            prompt_key=prompt_key,
        ) is None

        service = GeoPromptService(repository)
        assert service.create_version(
            tenant_id=other_tenant_id,
            prompt_key=prompt_key,
            text="Cross-tenant mutation",
            locale="en-US",
        ) is None

        db.refresh(prompt)
        assert prompt.version == 1
        assert prompt.is_active is True
        db.delete(prompt)
        db.commit()
