import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session, delete, select

from app.core.cache import CacheNamespace, redis_cache
from app.core.config import settings
from app.modules.geo_monitoring.infrastructure.models import (
    GeoMonitorRun,
    GeoMonitorSample,
    GeoPrompt,
)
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


def restore_geo_entitlement(
    session: Session, tenant: Tenant, previous_entitlement: bool | None
) -> None:
    entitlement = session.get(TenantPlanModule, (tenant.plan_id, "geo_monitoring"))
    if previous_entitlement is None:
        if entitlement is not None:
            session.delete(entitlement)
    elif entitlement is not None:
        entitlement.is_enabled = previous_entitlement
        session.add(entitlement)
    session.commit()
    redis_cache.bump_namespace(CacheNamespace.MODULE_ACCESS)


def test_geo_run_api_is_idempotent_and_cancellable(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
    normal_user_token_headers: dict[str, str],
) -> None:
    tenant, previous_entitlement = enable_geo_for_default_tenant(db)
    prompt_version_id: uuid.UUID | None = None
    run_id: uuid.UUID | None = None
    prompts_url = f"{settings.API_V1_STR}/geo/prompts"
    runs_url = f"{settings.API_V1_STR}/geo/runs"
    prompt_text = f"Run lifecycle prompt {uuid.uuid4()}"
    idempotency_key = f"run-{uuid.uuid4()}"
    headers = {
        **superuser_token_headers,
        "Idempotency-Key": idempotency_key,
    }
    body = {
        "requested_samples": 3,
        "surface_kind": "model_grounded_api",
        "surface_id": "mock-provider",
        "retrieval_provider": "mock-search",
        "generation_provider": "mock-llm",
        "model_id": "mock-model",
        "model_version": "2026-01",
        "protocol": "chat-completions",
        "search_mode": "web",
        "region": "us",
        "locale": "en-US",
        "sampling_method": "replicated",
    }

    try:
        prompt = client.post(
            prompts_url,
            headers=superuser_token_headers,
            json={"text": prompt_text, "locale": "en-US"},
        )
        assert prompt.status_code == 201, prompt.text
        prompt_version_id = uuid.UUID(prompt.json()["id"])
        request_body = {**body, "prompt_version_id": str(prompt_version_id)}

        created = client.post(runs_url, headers=headers, json=request_body)
        assert created.status_code == 201, created.text
        first = created.json()
        run_id = uuid.UUID(first["id"])
        assert first["status"] == "queued"
        assert first["requested_samples"] == 3
        assert len(first["samples"]) == 3
        assert [sample["sample_index"] for sample in first["samples"]] == [1, 2, 3]
        assert {sample["status"] for sample in first["samples"]} == {"queued"}
        assert {sample["model_id"] for sample in first["samples"]} == {"mock-model"}

        replay = client.post(runs_url, headers=headers, json=request_body)
        assert replay.status_code == 200, replay.text
        assert replay.json()["id"] == first["id"]
        assert len(replay.json()["samples"]) == 3

        conflict = client.post(
            runs_url,
            headers=headers,
            json={**request_body, "requested_samples": 4},
        )
        assert conflict.status_code == 409

        missing_key = client.post(
            runs_url,
            headers=superuser_token_headers,
            json=request_body,
        )
        assert missing_key.status_code == 422

        denied = client.post(
            runs_url,
            headers={
                **normal_user_token_headers,
                "Idempotency-Key": f"denied-{uuid.uuid4()}",
            },
            json=request_body,
        )
        assert denied.status_code == 403

        listed = client.get(runs_url, headers=superuser_token_headers)
        assert listed.status_code == 200, listed.text
        assert listed.json()["total"] >= 1
        assert any(item["id"] == first["id"] for item in listed.json()["items"])

        detail = client.get(
            f"{runs_url}/{run_id}",
            headers=superuser_token_headers,
        )
        assert detail.status_code == 200
        assert detail.json()["prompt_version_id"] == str(prompt_version_id)

        cancelled = client.post(
            f"{runs_url}/{run_id}/cancel",
            headers=superuser_token_headers,
        )
        assert cancelled.status_code == 200, cancelled.text
        assert cancelled.json()["status"] == "cancelled"
        assert {sample["status"] for sample in cancelled.json()["samples"]} == {
            "cancelled"
        }

        repeated_cancel = client.post(
            f"{runs_url}/{run_id}/cancel",
            headers=superuser_token_headers,
        )
        assert repeated_cancel.status_code == 200
        assert repeated_cancel.json()["status"] == "cancelled"

        invalid_count = client.post(
            runs_url,
            headers={
                **superuser_token_headers,
                "Idempotency-Key": f"invalid-{uuid.uuid4()}",
            },
            json={**request_body, "requested_samples": 21},
        )
        assert invalid_count.status_code == 422

        unknown_prompt = client.post(
            runs_url,
            headers={
                **superuser_token_headers,
                "Idempotency-Key": f"missing-{uuid.uuid4()}",
            },
            json={**request_body, "prompt_version_id": str(uuid.uuid4())},
        )
        assert unknown_prompt.status_code == 404
    finally:
        if run_id is not None:
            with PlatformTenantUnitOfWork(db, tenant.id, privileged=True):
                db.exec(
                    delete(GeoMonitorSample).where(
                        GeoMonitorSample.tenant_id == tenant.id,
                        GeoMonitorSample.run_id == run_id,
                    )
                )
                db.exec(
                    delete(GeoMonitorRun).where(
                        GeoMonitorRun.tenant_id == tenant.id,
                        GeoMonitorRun.id == run_id,
                    )
                )
                db.commit()
        if prompt_version_id is not None:
            with PlatformTenantUnitOfWork(db, tenant.id, privileged=True):
                db.exec(
                    delete(GeoPrompt).where(
                        GeoPrompt.tenant_id == tenant.id,
                        GeoPrompt.id == prompt_version_id,
                    )
                )
                db.commit()
        restore_geo_entitlement(db, tenant, previous_entitlement)


def test_run_repository_does_not_cross_tenant_boundaries(db: Session) -> None:
    from app.modules.geo_monitoring.infrastructure.run_repository import (
        GeoMonitorRunRepository,
    )

    tenant = db.exec(select(Tenant).where(Tenant.code == "default")).one()
    with PlatformTenantUnitOfWork(db, tenant.id, privileged=True):
        repository = GeoMonitorRunRepository(db)
        random_run_id = uuid.uuid4()
        assert repository.get(
            tenant_id=uuid.uuid4(), run_id=random_run_id
        ) is None
