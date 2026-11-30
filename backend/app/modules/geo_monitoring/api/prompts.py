"""Versioned Prompt management API."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError

from app.modules.geo_monitoring.application.prompts import GeoPromptService
from app.modules.geo_monitoring.infrastructure.repository import GeoPromptRepository
from app.modules.geo_monitoring.permissions import (
    MODULE_CODE,
    PROMPT_READ,
    PROMPT_WRITE,
)
from app.modules.geo_monitoring.schemas import (
    GeoPromptInput,
    GeoPromptPage,
    GeoPromptPublic,
)
from app.platform.web_api import (
    CurrentTenant,
    SessionDep,
    require_module_access,
)

router = APIRouter(prefix="/geo/prompts", tags=["geo-prompts"])


def get_prompt_service(session: SessionDep) -> GeoPromptService:
    return GeoPromptService(GeoPromptRepository(session))


def commit_or_conflict(session: SessionDep) -> None:
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Prompt version conflict; retry the request",
        ) from exc


@router.get(
    "",
    response_model=GeoPromptPage,
    dependencies=[Depends(require_module_access(MODULE_CODE, PROMPT_READ))],
)
def list_prompts(
    session: SessionDep,
    tenant: CurrentTenant,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    q: Annotated[str | None, Query(max_length=200)] = None,
) -> GeoPromptPage:
    prompts, total = get_prompt_service(session).repository.list_active(
        tenant_id=tenant.tenant_id,
        page=page,
        page_size=page_size,
        search=q,
    )
    return GeoPromptPage(
        items=[GeoPromptPublic.model_validate(prompt) for prompt in prompts],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "",
    response_model=GeoPromptPublic,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_module_access(MODULE_CODE, PROMPT_WRITE))],
)
def create_prompt(
    body: GeoPromptInput,
    session: SessionDep,
    tenant: CurrentTenant,
) -> GeoPromptPublic:
    try:
        prompt = get_prompt_service(session).create_prompt(
            tenant_id=tenant.tenant_id,
            text=body.text,
            locale=body.locale,
        )
        commit_or_conflict(session)
        session.refresh(prompt)
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Prompt could not be created; retry the request",
        ) from exc
    return GeoPromptPublic.model_validate(prompt)


@router.get(
    "/{prompt_key}",
    response_model=GeoPromptPublic,
    dependencies=[Depends(require_module_access(MODULE_CODE, PROMPT_READ))],
)
def read_prompt(
    prompt_key: uuid.UUID,
    session: SessionDep,
    tenant: CurrentTenant,
) -> GeoPromptPublic:
    prompt = get_prompt_service(session).repository.get_latest(
        tenant_id=tenant.tenant_id,
        prompt_key=prompt_key,
    )
    if prompt is None:
        raise HTTPException(status_code=404, detail="Prompt not found")
    return GeoPromptPublic.model_validate(prompt)


@router.get(
    "/{prompt_key}/versions",
    response_model=list[GeoPromptPublic],
    dependencies=[Depends(require_module_access(MODULE_CODE, PROMPT_READ))],
)
def list_prompt_versions(
    prompt_key: uuid.UUID,
    session: SessionDep,
    tenant: CurrentTenant,
) -> list[GeoPromptPublic]:
    versions = get_prompt_service(session).repository.list_versions(
        tenant_id=tenant.tenant_id,
        prompt_key=prompt_key,
    )
    if not versions:
        raise HTTPException(status_code=404, detail="Prompt not found")
    return [GeoPromptPublic.model_validate(version) for version in versions]


@router.post(
    "/{prompt_key}/versions",
    response_model=GeoPromptPublic,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_module_access(MODULE_CODE, PROMPT_WRITE))],
)
def create_prompt_version(
    prompt_key: uuid.UUID,
    body: GeoPromptInput,
    session: SessionDep,
    tenant: CurrentTenant,
) -> GeoPromptPublic:
    try:
        prompt = get_prompt_service(session).create_version(
            tenant_id=tenant.tenant_id,
            prompt_key=prompt_key,
            text=body.text,
            locale=body.locale,
        )
        if prompt is None:
            session.rollback()
            raise HTTPException(status_code=404, detail="Prompt not found")
        commit_or_conflict(session)
        session.refresh(prompt)
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Prompt version conflict; retry the request",
        ) from exc
    except HTTPException:
        raise
    return GeoPromptPublic.model_validate(prompt)


@router.delete(
    "/{prompt_key}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_module_access(MODULE_CODE, PROMPT_WRITE))],
)
def deactivate_prompt(
    prompt_key: uuid.UUID,
    session: SessionDep,
    tenant: CurrentTenant,
) -> Response:
    deactivated = get_prompt_service(session).deactivate(
        tenant_id=tenant.tenant_id,
        prompt_key=prompt_key,
    )
    if not deactivated:
        session.rollback()
        raise HTTPException(status_code=404, detail="Prompt not found")
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
