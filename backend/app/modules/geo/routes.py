import hashlib
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from app.modules.geo.infrastructure import (
    GeoAnswerSnapshot, GeoBrand, GeoCompetitor, GeoMonitoringRun, GeoPrompt,
    GeoProviderConnection, GeoTenantUowDep, encrypt_provider_api_key, provider_api_key_hint,
)
from app.modules.geo.contracts import (
    GeoAnswerSnapshotPage, GeoAnswerSnapshotPublic, GeoBrandCreate, GeoBrandPage, GeoBrandPublic, GeoBrandUpdate,
    GeoCompetitorCreate, GeoCompetitorPage, GeoCompetitorPublic, GeoCompetitorUpdate, GeoDashboardPublic,
    GeoMonitoringRunPage, GeoMonitoringRunPublic, GeoPromptCreate, GeoPromptPage, GeoPromptPublic, GeoPromptUpdate,
    GeoProviderCatalogEntry, GeoProviderConnectionCreate, GeoProviderConnectionPage, GeoProviderConnectionPublic,
    GeoProviderConnectionUpdate,
)
from app.platform.web_api import CurrentPrincipal, CurrentTenant, normalize_pagination, require_module_access

router = APIRouter(prefix="/geo", tags=["geo"])
PROVIDER_CATALOG = (
    GeoProviderCatalogEntry(code="openai", name="OpenAI", api_family="openai"),
    GeoProviderCatalogEntry(code="anthropic", name="Anthropic", api_family="anthropic"),
    GeoProviderCatalogEntry(code="google", name="Google Gemini", api_family="google"),
    GeoProviderCatalogEntry(code="perplexity", name="Perplexity", api_family="openai-compatible"),
    GeoProviderCatalogEntry(code="deepseek", name="DeepSeek", api_family="openai-compatible"),
)


def _commit(uow: GeoTenantUowDep) -> None:
    try:
        uow.session.commit()
    except IntegrityError as exc:
        uow.session.rollback()
        raise HTTPException(status_code=409, detail="Duplicate record or invalid reference") from exc


def _brand(uow: GeoTenantUowDep, brand_id: uuid.UUID) -> GeoBrand:
    row = uow.session.exec(select(GeoBrand).where(GeoBrand.id == brand_id)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Brand not found")
    return row


def _hash_prompt(value: str) -> str:
    return hashlib.sha256(" ".join(value.casefold().split()).encode("utf-8")).hexdigest()


@router.get("/dashboard", response_model=GeoDashboardPublic, dependencies=[Depends(require_module_access("geo", "geo:dashboard:read"))])
def read_dashboard(uow: GeoTenantUowDep) -> GeoDashboardPublic:
    s = uow.session
    brands = s.exec(select(func.count()).select_from(GeoBrand)).one()
    competitors = s.exec(select(func.count()).select_from(GeoCompetitor)).one()
    prompts = s.exec(select(func.count()).select_from(GeoPrompt).where(GeoPrompt.is_enabled.is_(True))).one()
    providers = s.exec(select(func.count()).select_from(GeoProviderConnection).where(GeoProviderConnection.is_enabled.is_(True))).one()
    runs = s.exec(select(func.count()).select_from(GeoMonitoringRun)).one()
    answers = s.exec(select(func.count()).select_from(GeoAnswerSnapshot)).one()
    mentions = s.exec(select(func.count()).select_from(GeoAnswerSnapshot).where(GeoAnswerSnapshot.brand_mentioned.is_(True))).one()
    latest = s.exec(select(GeoMonitoringRun).order_by(GeoMonitoringRun.created_at.desc()).limit(1)).first()
    return GeoDashboardPublic(brand_count=brands, competitor_count=competitors, active_prompt_count=prompts,
        enabled_provider_count=providers, run_count=runs, answer_count=answers,
        brand_mention_rate=round(mentions / answers * 100, 2) if answers else 0.0,
        latest_run=GeoMonitoringRunPublic.model_validate(latest) if latest else None)


@router.get("/provider-catalog", response_model=list[GeoProviderCatalogEntry], dependencies=[Depends(require_module_access("geo", "geo:provider:list"))])
def read_provider_catalog() -> list[GeoProviderCatalogEntry]:
    return list(PROVIDER_CATALOG)


@router.get("/brands", response_model=GeoBrandPage, dependencies=[Depends(require_module_access("geo", "geo:brand:list"))])
def read_brands(uow: GeoTenantUowDep, page: int = 1, page_size: int = 20, keyword: str | None = None) -> GeoBrandPage:
    page, page_size = normalize_pagination(page=page, page_size=page_size)
    filters = [GeoBrand.is_active.is_(True)]
    if keyword:
        filters.append(GeoBrand.name.ilike(f"%{keyword.strip()}%"))
    total = uow.session.exec(select(func.count()).select_from(GeoBrand).where(*filters)).one()
    rows = uow.session.exec(select(GeoBrand).where(*filters).order_by(GeoBrand.updated_at.desc()).offset((page-1)*page_size).limit(page_size)).all()
    return GeoBrandPage(items=[GeoBrandPublic.model_validate(x) for x in rows], total=total, page=page, page_size=page_size)


@router.post("/brands", response_model=GeoBrandPublic, status_code=201, dependencies=[Depends(require_module_access("geo", "geo:brand:create"))])
def create_brand(payload: GeoBrandCreate, uow: GeoTenantUowDep, principal: CurrentPrincipal, tenant: CurrentTenant) -> GeoBrandPublic:
    row = GeoBrand(tenant_id=tenant.tenant_id, created_by=principal.id, name=payload.name.strip(),
        website_url=str(payload.website_url) if payload.website_url else None, industry=payload.industry,
        description=payload.description, aliases=[x.strip() for x in payload.aliases if x.strip()])
    uow.session.add(row)
    _commit(uow)
    uow.session.refresh(row)
    return GeoBrandPublic.model_validate(row)


@router.patch("/brands/{brand_id}", response_model=GeoBrandPublic, dependencies=[Depends(require_module_access("geo", "geo:brand:update"))])
def update_brand(brand_id: uuid.UUID, payload: GeoBrandUpdate, uow: GeoTenantUowDep) -> GeoBrandPublic:
    row = _brand(uow, brand_id)
    values = payload.model_dump(exclude_unset=True)
    if any(k in values and values[k] is None for k in ("name", "aliases", "is_active")):
        raise HTTPException(status_code=422, detail="Required brand fields cannot be null")
    if "website_url" in values:
        values["website_url"] = str(values["website_url"]) if values["website_url"] else None
    if "aliases" in values:
        values["aliases"] = [x.strip() for x in values["aliases"] if x.strip()]
    for field, value in values.items():
        setattr(row, field, value)
    row.updated_at = datetime.now(UTC)
    uow.session.add(row)
    _commit(uow)
    uow.session.refresh(row)
    return GeoBrandPublic.model_validate(row)


@router.delete("/brands/{brand_id}", status_code=204, dependencies=[Depends(require_module_access("geo", "geo:brand:delete"))])
def archive_brand(brand_id: uuid.UUID, uow: GeoTenantUowDep) -> None:
    row = _brand(uow, brand_id)
    row.is_active = False
    row.updated_at = datetime.now(UTC)
    uow.session.add(row)
    _commit(uow)


@router.get("/competitors", response_model=GeoCompetitorPage, dependencies=[Depends(require_module_access("geo", "geo:competitor:list"))])
def read_competitors(uow: GeoTenantUowDep, page: int = 1, page_size: int = 20, brand_id: uuid.UUID | None = None, keyword: str | None = None) -> GeoCompetitorPage:
    page, page_size = normalize_pagination(page=page, page_size=page_size)
    filters = [GeoCompetitor.is_active.is_(True)]
    if brand_id:
        filters.append(GeoCompetitor.brand_id == brand_id)
    if keyword:
        filters.append(GeoCompetitor.name.ilike(f"%{keyword.strip()}%"))
    total = uow.session.exec(select(func.count()).select_from(GeoCompetitor).where(*filters)).one()
    rows = uow.session.exec(select(GeoCompetitor).where(*filters).order_by(GeoCompetitor.updated_at.desc()).offset((page-1)*page_size).limit(page_size)).all()
    return GeoCompetitorPage(items=[GeoCompetitorPublic.model_validate(x) for x in rows], total=total, page=page, page_size=page_size)


@router.post("/competitors", response_model=GeoCompetitorPublic, status_code=201, dependencies=[Depends(require_module_access("geo", "geo:competitor:create"))])
def create_competitor(payload: GeoCompetitorCreate, uow: GeoTenantUowDep, principal: CurrentPrincipal, tenant: CurrentTenant) -> GeoCompetitorPublic:
    brand = _brand(uow, payload.brand_id)
    if not brand.is_active:
        raise HTTPException(status_code=409, detail="Brand is archived")
    row = GeoCompetitor(tenant_id=tenant.tenant_id, brand_id=brand.id, created_by=principal.id, name=payload.name.strip(),
        website_url=str(payload.website_url) if payload.website_url else None, description=payload.description)
    uow.session.add(row)
    _commit(uow)
    uow.session.refresh(row)
    return GeoCompetitorPublic.model_validate(row)


@router.patch("/competitors/{competitor_id}", response_model=GeoCompetitorPublic, dependencies=[Depends(require_module_access("geo", "geo:competitor:update"))])
def update_competitor(competitor_id: uuid.UUID, payload: GeoCompetitorUpdate, uow: GeoTenantUowDep) -> GeoCompetitorPublic:
    row = uow.session.exec(select(GeoCompetitor).where(GeoCompetitor.id == competitor_id)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Competitor not found")
    values = payload.model_dump(exclude_unset=True)
    if any(k in values and values[k] is None for k in ("name", "is_active")):
        raise HTTPException(status_code=422, detail="Required competitor fields cannot be null")
    if "website_url" in values:
        values["website_url"] = str(values["website_url"]) if values["website_url"] else None
    for field, value in values.items():
        setattr(row, field, value)
    row.updated_at = datetime.now(UTC)
    uow.session.add(row)
    _commit(uow)
    uow.session.refresh(row)
    return GeoCompetitorPublic.model_validate(row)


@router.delete("/competitors/{competitor_id}", status_code=204, dependencies=[Depends(require_module_access("geo", "geo:competitor:delete"))])
def archive_competitor(competitor_id: uuid.UUID, uow: GeoTenantUowDep) -> None:
    row = uow.session.exec(select(GeoCompetitor).where(GeoCompetitor.id == competitor_id)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Competitor not found")
    row.is_active = False
    row.updated_at = datetime.now(UTC)
    uow.session.add(row)
    _commit(uow)


@router.get("/prompts", response_model=GeoPromptPage, dependencies=[Depends(require_module_access("geo", "geo:prompt:list"))])
def read_prompts(uow: GeoTenantUowDep, page: int = 1, page_size: int = 20, brand_id: uuid.UUID | None = None, keyword: str | None = None) -> GeoPromptPage:
    page, page_size = normalize_pagination(page=page, page_size=page_size)
    filters = [GeoPrompt.is_enabled.is_(True)]
    if brand_id:
        filters.append(GeoPrompt.brand_id == brand_id)
    if keyword:
        filters.append(GeoPrompt.prompt_text.ilike(f"%{keyword.strip()}%"))
    total = uow.session.exec(select(func.count()).select_from(GeoPrompt).where(*filters)).one()
    rows = uow.session.exec(select(GeoPrompt).where(*filters).order_by(GeoPrompt.updated_at.desc()).offset((page-1)*page_size).limit(page_size)).all()
    return GeoPromptPage(items=[GeoPromptPublic.model_validate(x) for x in rows], total=total, page=page, page_size=page_size)


@router.post("/prompts", response_model=GeoPromptPublic, status_code=201, dependencies=[Depends(require_module_access("geo", "geo:prompt:create"))])
def create_prompt(payload: GeoPromptCreate, uow: GeoTenantUowDep, principal: CurrentPrincipal, tenant: CurrentTenant) -> GeoPromptPublic:
    brand = _brand(uow, payload.brand_id)
    if not brand.is_active:
        raise HTTPException(status_code=409, detail="Brand is archived")
    prompt_text = payload.prompt_text.strip()
    row = GeoPrompt(tenant_id=tenant.tenant_id, brand_id=brand.id, created_by=principal.id, prompt_text=prompt_text,
        prompt_hash=_hash_prompt(prompt_text), topic=payload.topic, intent=payload.intent, locale=payload.locale,
        country_code=payload.country_code.upper(), frequency_hours=payload.frequency_hours)
    uow.session.add(row)
    _commit(uow)
    uow.session.refresh(row)
    return GeoPromptPublic.model_validate(row)


@router.patch("/prompts/{prompt_id}", response_model=GeoPromptPublic, dependencies=[Depends(require_module_access("geo", "geo:prompt:update"))])
def update_prompt(prompt_id: uuid.UUID, payload: GeoPromptUpdate, uow: GeoTenantUowDep) -> GeoPromptPublic:
    row = uow.session.exec(select(GeoPrompt).where(GeoPrompt.id == prompt_id)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Prompt not found")
    values = payload.model_dump(exclude_unset=True)
    for field in ("prompt_text", "intent", "locale", "country_code", "frequency_hours", "is_enabled"):
        if field in values and values[field] is None:
            raise HTTPException(status_code=422, detail=f"{field} cannot be null")
    if "prompt_text" in values:
        values["prompt_text"] = values["prompt_text"].strip()
        values["prompt_hash"] = _hash_prompt(values["prompt_text"])
    for field, value in values.items():
        setattr(row, field, value)
    row.updated_at = datetime.now(UTC)
    uow.session.add(row)
    _commit(uow)
    uow.session.refresh(row)
    return GeoPromptPublic.model_validate(row)


@router.delete("/prompts/{prompt_id}", status_code=204, dependencies=[Depends(require_module_access("geo", "geo:prompt:delete"))])
def disable_prompt(prompt_id: uuid.UUID, uow: GeoTenantUowDep) -> None:
    row = uow.session.exec(select(GeoPrompt).where(GeoPrompt.id == prompt_id)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Prompt not found")
    row.is_enabled = False
    row.updated_at = datetime.now(UTC)
    uow.session.add(row)
    _commit(uow)


@router.get("/providers", response_model=GeoProviderConnectionPage, dependencies=[Depends(require_module_access("geo", "geo:provider:list"))])
def read_providers(uow: GeoTenantUowDep, page: int = 1, page_size: int = 20) -> GeoProviderConnectionPage:
    page, page_size = normalize_pagination(page=page, page_size=page_size)
    filters = [GeoProviderConnection.is_enabled.is_(True)]
    total = uow.session.exec(select(func.count()).select_from(GeoProviderConnection).where(*filters)).one()
    rows = uow.session.exec(select(GeoProviderConnection).where(*filters).order_by(GeoProviderConnection.updated_at.desc()).offset((page-1)*page_size).limit(page_size)).all()
    return GeoProviderConnectionPage(items=[GeoProviderConnectionPublic.model_validate(x) for x in rows], total=total, page=page, page_size=page_size)


@router.post("/providers", response_model=GeoProviderConnectionPublic, status_code=201, dependencies=[Depends(require_module_access("geo", "geo:provider:create"))])
def create_provider(payload: GeoProviderConnectionCreate, uow: GeoTenantUowDep, principal: CurrentPrincipal, tenant: CurrentTenant) -> GeoProviderConnectionPublic:
    key = payload.api_key.get_secret_value()
    row = GeoProviderConnection(tenant_id=tenant.tenant_id, created_by=principal.id, provider_code=payload.provider_code,
        model_name=payload.model_name.strip(), display_name=(payload.display_name or f"{payload.provider_code} / {payload.model_name}").strip(),
        api_key_ciphertext=encrypt_provider_api_key(key), api_key_hint=provider_api_key_hint(key))
    uow.session.add(row)
    _commit(uow)
    uow.session.refresh(row)
    return GeoProviderConnectionPublic.model_validate(row)


@router.patch("/providers/{provider_id}", response_model=GeoProviderConnectionPublic, dependencies=[Depends(require_module_access("geo", "geo:provider:update"))])
def update_provider(provider_id: uuid.UUID, payload: GeoProviderConnectionUpdate, uow: GeoTenantUowDep) -> GeoProviderConnectionPublic:
    row = uow.session.exec(select(GeoProviderConnection).where(GeoProviderConnection.id == provider_id)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Provider connection not found")
    values = payload.model_dump(exclude_unset=True)
    key = values.pop("api_key", None)
    if any(k in values and values[k] is None for k in ("display_name", "is_enabled")):
        raise HTTPException(status_code=422, detail="Provider fields cannot be null")
    if key is not None:
        raw = key.get_secret_value()
        row.api_key_ciphertext = encrypt_provider_api_key(raw)
        row.api_key_hint = provider_api_key_hint(raw)
    for field, value in values.items():
        setattr(row, field, value)
    row.updated_at = datetime.now(UTC)
    uow.session.add(row)
    _commit(uow)
    uow.session.refresh(row)
    return GeoProviderConnectionPublic.model_validate(row)


@router.delete("/providers/{provider_id}", status_code=204, dependencies=[Depends(require_module_access("geo", "geo:provider:delete"))])
def disable_provider(provider_id: uuid.UUID, uow: GeoTenantUowDep) -> None:
    row = uow.session.exec(select(GeoProviderConnection).where(GeoProviderConnection.id == provider_id)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Provider connection not found")
    row.is_enabled = False
    row.updated_at = datetime.now(UTC)
    uow.session.add(row)
    _commit(uow)


@router.get("/runs", response_model=GeoMonitoringRunPage, dependencies=[Depends(require_module_access("geo", "geo:run:list"))])
def read_runs(uow: GeoTenantUowDep, page: int = 1, page_size: int = 20, brand_id: uuid.UUID | None = None, status: str | None = None) -> GeoMonitoringRunPage:
    page, page_size = normalize_pagination(page=page, page_size=page_size)
    filters = []
    if brand_id:
        filters.append(GeoMonitoringRun.brand_id == brand_id)
    if status:
        filters.append(GeoMonitoringRun.status == status)
    total = uow.session.exec(select(func.count()).select_from(GeoMonitoringRun).where(*filters)).one()
    rows = uow.session.exec(select(GeoMonitoringRun).where(*filters).order_by(GeoMonitoringRun.created_at.desc()).offset((page-1)*page_size).limit(page_size)).all()
    return GeoMonitoringRunPage(items=[GeoMonitoringRunPublic.model_validate(x) for x in rows], total=total, page=page, page_size=page_size)


@router.get("/runs/{run_id}/answers", response_model=GeoAnswerSnapshotPage, dependencies=[Depends(require_module_access("geo", "geo:run:list"))])
def read_run_answers(run_id: uuid.UUID, uow: GeoTenantUowDep, page: int = 1, page_size: int = 50) -> GeoAnswerSnapshotPage:
    page, page_size = normalize_pagination(page=page, page_size=page_size)
    run = uow.session.exec(select(GeoMonitoringRun).where(GeoMonitoringRun.id == run_id)).first()
    if run is None:
        raise HTTPException(status_code=404, detail="Monitoring run not found")
    total = uow.session.exec(select(func.count()).select_from(GeoAnswerSnapshot).where(GeoAnswerSnapshot.run_id == run_id)).one()
    rows = uow.session.exec(select(GeoAnswerSnapshot).where(GeoAnswerSnapshot.run_id == run_id).order_by(GeoAnswerSnapshot.captured_at.desc()).offset((page-1)*page_size).limit(page_size)).all()
    return GeoAnswerSnapshotPage(items=[GeoAnswerSnapshotPublic.model_validate(x) for x in rows], total=total, page=page, page_size=page_size)
