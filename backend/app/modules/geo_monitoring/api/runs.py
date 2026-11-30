"""Tenant-scoped monitoring run lifecycle API."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError

from app.modules.geo_monitoring.application.runs import (
    GeoMonitorRunService,
    IdempotencyConflictError,
    MonitorSampleSpec,
    PromptVersionNotFoundError,
    RunStateConflictError,
)
from app.modules.geo_monitoring.domain.entities import SurfaceKind
from app.modules.geo_monitoring.infrastructure.models import (
    GeoMonitorRun,
    GeoMonitorSample,
)
from app.modules.geo_monitoring.infrastructure.run_repository import (
    GeoMonitorRunRepository,
)
from app.modules.geo_monitoring.permissions import (
    MODULE_CODE,
    RUN_CANCEL,
    RUN_CREATE,
    RUN_READ,
)
from app.modules.geo_monitoring.schemas import (
    GeoMonitorRunCreate,
    GeoMonitorRunDetail,
    GeoMonitorRunPage,
    GeoMonitorRunPublic,
    GeoMonitorSamplePublic,
)
from app.platform.web_api import (
    CurrentPrincipal,
    CurrentTenant,
    SessionDep,
    require_module_access,
)

router = APIRouter(prefix="/geo/runs", tags=["geo-runs"])


def get_run_service(session: SessionDep) -> GeoMonitorRunService:
    return GeoMonitorRunService(GeoMonitorRunRepository(session))


def commit_or_conflict(session: SessionDep) -> None:
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Monitoring run conflict; retry the request",
        ) from exc


def build_run_detail(
    run: GeoMonitorRun, samples: list[GeoMonitorSample]
) -> GeoMonitorRunDetail:
    return GeoMonitorRunDetail(
        **GeoMonitorRunPublic.model_validate(run).model_dump(),
        samples=[
            GeoMonitorSamplePublic.model_validate(sample) for sample in samples
        ],
    )


@router.post(
    "",
    response_model=GeoMonitorRunDetail,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_module_access(MODULE_CODE, RUN_CREATE))],
)
def create_run(
    body: GeoMonitorRunCreate,
    response: Response,
    session: SessionDep,
    tenant: CurrentTenant,
    principal: CurrentPrincipal,
    idempotency_key: Annotated[
        str, Header(alias="Idempotency-Key", min_length=8, max_length=128)
    ],
) -> GeoMonitorRunDetail:
    normalized_key = idempotency_key.strip()
    if not normalized_key:
        raise HTTPException(status_code=422, detail="Idempotency-Key is required")
    service = get_run_service(session)
    try:
        run, samples, created = service.create_run(
            tenant_id=tenant.tenant_id,
            created_by=principal.id,
            idempotency_key=normalized_key,
            prompt_version_id=body.prompt_version_id,
            requested_samples=body.requested_samples,
            surface_id=body.surface_id,
            sampling_method=body.sampling_method,
            sample_spec=MonitorSampleSpec(
                surface_kind=body.surface_kind,
                surface_id=body.surface_id,
                retrieval_provider=body.retrieval_provider,
                generation_provider=body.generation_provider,
                model_id=body.model_id,
                model_version=body.model_version,
                protocol=body.protocol,
                search_mode=body.search_mode,
                region=body.region,
                locale=body.locale,
                sampling_method=body.sampling_method,
            ),
        )
        commit_or_conflict(session)
        response.status_code = (
            status.HTTP_201_CREATED if created else status.HTTP_200_OK
        )
        return build_run_detail(run, samples)
    except PromptVersionNotFoundError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Prompt version not found",
        ) from exc
    except IdempotencyConflictError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Monitoring run conflict; retry the request",
        ) from exc


@router.get(
    "",
    response_model=GeoMonitorRunPage,
    dependencies=[Depends(require_module_access(MODULE_CODE, RUN_READ))],
)
def list_runs(
    session: SessionDep,
    tenant: CurrentTenant,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> GeoMonitorRunPage:
    runs, total = get_run_service(session).repository.list_runs(
        tenant_id=tenant.tenant_id,
        page=page,
        page_size=page_size,
    )
    return GeoMonitorRunPage(
        items=[GeoMonitorRunPublic.model_validate(run) for run in runs],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/{run_id}",
    response_model=GeoMonitorRunDetail,
    dependencies=[Depends(require_module_access(MODULE_CODE, RUN_READ))],
)
def read_run(
    run_id: uuid.UUID,
    session: SessionDep,
    tenant: CurrentTenant,
) -> GeoMonitorRunDetail:
    result = get_run_service(session).get_run(
        tenant_id=tenant.tenant_id, run_id=run_id
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Monitoring run not found")
    return build_run_detail(*result)


@router.post(
    "/{run_id}/cancel",
    response_model=GeoMonitorRunDetail,
    dependencies=[Depends(require_module_access(MODULE_CODE, RUN_CANCEL))],
)
def cancel_run(
    run_id: uuid.UUID,
    session: SessionDep,
    tenant: CurrentTenant,
) -> GeoMonitorRunDetail:
    try:
        result = get_run_service(session).cancel_run(
            tenant_id=tenant.tenant_id, run_id=run_id
        )
        if result is None:
            session.rollback()
            raise HTTPException(
                status_code=404, detail="Monitoring run not found"
            )
        session.commit()
        return build_run_detail(*result)
    except RunStateConflictError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
