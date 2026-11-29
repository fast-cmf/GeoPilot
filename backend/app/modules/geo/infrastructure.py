"""GEO domain models, provider-secret encryption and tenant unit of work."""

import hashlib
import uuid
from base64 import urlsafe_b64encode
from collections.abc import Generator
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any

from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends
from sqlalchemy import DateTime, ForeignKeyConstraint, Numeric, Text, UniqueConstraint, event, inspect, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import with_loader_criteria
from sqlmodel import Field, Session, SQLModel

from app.core.clock import get_datetime_utc
from app.core.config import settings
from app.platform.web_api import CurrentTenant, SessionDep


class GeoBrand(SQLModel, table=True):
    __tablename__ = "brand"
    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_geo_brand_tenant_name"),
        UniqueConstraint("id", "tenant_id", name="uq_geo_brand_id_tenant_id"),
        {"schema": "geo"},
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    tenant_id: uuid.UUID = Field(index=True, nullable=False)
    name: str = Field(min_length=1, max_length=160)
    website_url: str | None = Field(default=None, max_length=500)
    industry: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=4000)
    aliases: list[str] = Field(default_factory=list, sa_type=JSONB)
    is_active: bool = Field(default=True, nullable=False)
    created_by: uuid.UUID = Field(nullable=False)
    created_at: datetime = Field(default_factory=get_datetime_utc, sa_type=DateTime(timezone=True))
    updated_at: datetime = Field(default_factory=get_datetime_utc, sa_type=DateTime(timezone=True))


class GeoCompetitor(SQLModel, table=True):
    __tablename__ = "competitor"
    __table_args__ = (
        ForeignKeyConstraint(["brand_id", "tenant_id"], ["geo.brand.id", "geo.brand.tenant_id"], ondelete="RESTRICT"),
        UniqueConstraint("tenant_id", "brand_id", "name", name="uq_geo_competitor_tenant_brand_name"),
        UniqueConstraint("id", "tenant_id", name="uq_geo_competitor_id_tenant_id"),
        {"schema": "geo"},
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    tenant_id: uuid.UUID = Field(index=True, nullable=False)
    brand_id: uuid.UUID = Field(index=True, nullable=False)
    name: str = Field(min_length=1, max_length=160)
    website_url: str | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=2000)
    is_active: bool = Field(default=True, nullable=False)
    created_by: uuid.UUID = Field(nullable=False)
    created_at: datetime = Field(default_factory=get_datetime_utc, sa_type=DateTime(timezone=True))
    updated_at: datetime = Field(default_factory=get_datetime_utc, sa_type=DateTime(timezone=True))


class GeoPrompt(SQLModel, table=True):
    __tablename__ = "prompt"
    __table_args__ = (
        ForeignKeyConstraint(["brand_id", "tenant_id"], ["geo.brand.id", "geo.brand.tenant_id"], ondelete="RESTRICT"),
        UniqueConstraint("tenant_id", "brand_id", "prompt_hash", name="uq_geo_prompt_tenant_brand_hash"),
        UniqueConstraint("id", "tenant_id", name="uq_geo_prompt_id_tenant_id"),
        {"schema": "geo"},
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    tenant_id: uuid.UUID = Field(index=True, nullable=False)
    brand_id: uuid.UUID = Field(index=True, nullable=False)
    prompt_text: str = Field(min_length=1, max_length=2000)
    prompt_hash: str = Field(min_length=64, max_length=64, nullable=False)
    topic: str | None = Field(default=None, max_length=120)
    intent: str = Field(default="informational", max_length=40)
    locale: str = Field(default="zh-CN", max_length=20)
    country_code: str = Field(default="CN", max_length=2)
    frequency_hours: int = Field(default=24, ge=1, le=168)
    is_enabled: bool = Field(default=True, nullable=False)
    next_run_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True), index=True)
    created_by: uuid.UUID = Field(nullable=False)
    created_at: datetime = Field(default_factory=get_datetime_utc, sa_type=DateTime(timezone=True))
    updated_at: datetime = Field(default_factory=get_datetime_utc, sa_type=DateTime(timezone=True))


class GeoProviderConnection(SQLModel, table=True):
    __tablename__ = "provider_connection"
    __table_args__ = (
        UniqueConstraint("tenant_id", "provider_code", "model_name", name="uq_geo_provider_tenant_provider_model"),
        UniqueConstraint("id", "tenant_id", name="uq_geo_provider_id_tenant_id"),
        {"schema": "geo"},
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    tenant_id: uuid.UUID = Field(index=True, nullable=False)
    provider_code: str = Field(min_length=1, max_length=40)
    model_name: str = Field(min_length=1, max_length=120)
    display_name: str = Field(min_length=1, max_length=160)
    api_key_ciphertext: str = Field(nullable=False, max_length=4096)
    api_key_hint: str = Field(min_length=4, max_length=4)
    is_enabled: bool = Field(default=True, nullable=False)
    last_tested_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    last_test_status: str | None = Field(default=None, max_length=40)
    created_by: uuid.UUID = Field(nullable=False)
    created_at: datetime = Field(default_factory=get_datetime_utc, sa_type=DateTime(timezone=True))
    updated_at: datetime = Field(default_factory=get_datetime_utc, sa_type=DateTime(timezone=True))


class GeoMonitoringRun(SQLModel, table=True):
    __tablename__ = "monitoring_run"
    __table_args__ = (
        ForeignKeyConstraint(["brand_id", "tenant_id"], ["geo.brand.id", "geo.brand.tenant_id"], ondelete="RESTRICT"),
        UniqueConstraint("id", "tenant_id", name="uq_geo_run_id_tenant_id"),
        {"schema": "geo"},
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    tenant_id: uuid.UUID = Field(index=True, nullable=False)
    brand_id: uuid.UUID = Field(index=True, nullable=False)
    status: str = Field(default="queued", max_length=24, index=True)
    trigger_source: str = Field(default="manual", max_length=24)
    prompt_count: int = Field(default=0, ge=0)
    provider_count: int = Field(default=0, ge=0)
    total_queries: int = Field(default=0, ge=0)
    completed_queries: int = Field(default=0, ge=0)
    failed_queries: int = Field(default=0, ge=0)
    total_prompt_tokens: int = Field(default=0, ge=0)
    total_completion_tokens: int = Field(default=0, ge=0)
    estimated_cost_usd: Decimal = Field(default=Decimal("0"), sa_type=Numeric(14, 6))
    started_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    completed_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    error_summary: str | None = Field(default=None, max_length=2000)
    created_by: uuid.UUID = Field(nullable=False)
    created_at: datetime = Field(default_factory=get_datetime_utc, sa_type=DateTime(timezone=True))


class GeoAnswerSnapshot(SQLModel, table=True):
    __tablename__ = "answer_snapshot"
    __table_args__ = (
        ForeignKeyConstraint(["run_id", "tenant_id"], ["geo.monitoring_run.id", "geo.monitoring_run.tenant_id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["brand_id", "tenant_id"], ["geo.brand.id", "geo.brand.tenant_id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["prompt_id", "tenant_id"], ["geo.prompt.id", "geo.prompt.tenant_id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["provider_connection_id", "tenant_id"], ["geo.provider_connection.id", "geo.provider_connection.tenant_id"], ondelete="RESTRICT"),
        UniqueConstraint("tenant_id", "run_id", "prompt_id", "provider_connection_id", name="uq_geo_answer_run_prompt_provider"),
        UniqueConstraint("id", "tenant_id", name="uq_geo_answer_id_tenant_id"),
        {"schema": "geo"},
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    tenant_id: uuid.UUID = Field(index=True, nullable=False)
    run_id: uuid.UUID = Field(index=True, nullable=False)
    brand_id: uuid.UUID = Field(index=True, nullable=False)
    prompt_id: uuid.UUID = Field(index=True, nullable=False)
    provider_connection_id: uuid.UUID = Field(index=True, nullable=False)
    provider_code: str = Field(max_length=40)
    model_name: str = Field(max_length=120)
    answer_text: str = Field(sa_type=Text, nullable=False)
    brand_mentioned: bool = Field(default=False, nullable=False)
    mention_position: int | None = Field(default=None, ge=1)
    sentiment: str = Field(default="unknown", max_length=24)
    cited_sources: list[dict[str, Any]] = Field(default_factory=list, sa_type=JSONB)
    response_metadata: dict[str, Any] = Field(default_factory=dict, sa_type=JSONB)
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    estimated_cost_usd: Decimal = Field(default=Decimal("0"), sa_type=Numeric(14, 6))
    latency_ms: int | None = Field(default=None, ge=0)
    captured_at: datetime = Field(default_factory=get_datetime_utc, sa_type=DateTime(timezone=True))


GEO_TENANT_SCOPED_MODELS = (GeoBrand, GeoCompetitor, GeoPrompt, GeoProviderConnection, GeoMonitoringRun, GeoAnswerSnapshot)
GEO_APPEND_ONLY_MODELS = (GeoAnswerSnapshot,)


def _fernet() -> Fernet:
    configured = settings.GEO_CREDENTIALS_ENCRYPTION_KEY
    key = configured.encode("ascii") if configured else urlsafe_b64encode(hashlib.sha256(settings.SECRET_KEY.encode()).digest())
    try:
        return Fernet(key)
    except (TypeError, ValueError) as exc:
        raise RuntimeError("GEO_CREDENTIALS_ENCRYPTION_KEY must be a valid Fernet key") from exc


def encrypt_provider_api_key(api_key: str) -> str:
    return _fernet().encrypt(api_key.encode()).decode("ascii")


def decrypt_provider_api_key(ciphertext: str) -> str:
    try:
        return _fernet().decrypt(ciphertext.encode("ascii")).decode()
    except InvalidToken as exc:
        raise RuntimeError("Unable to decrypt GEO provider credential; verify the encryption key") from exc


def provider_api_key_hint(api_key: str) -> str:
    return api_key[-4:].rjust(4, "*")


class TenantScopeError(RuntimeError):
    """Raised when a GEO operation escapes its tenant boundary."""


@dataclass
class GeoTenantUnitOfWork:
    session: Session
    tenant_id: uuid.UUID

    def __enter__(self) -> "GeoTenantUnitOfWork":
        existing = self.session.info.get("geo_tenant_id")
        if existing is not None and existing != self.tenant_id:
            raise TenantScopeError("A session cannot serve multiple tenants")
        self.session.info["geo_tenant_id"] = self.tenant_id
        if self.session.in_transaction():
            self.session.execute(text("SELECT set_config('app.tenant_id', :tenant_id, true)"), {"tenant_id": str(self.tenant_id)})
        return self

    def __exit__(self, exc_type: Any, exc_value: Any, traceback: Any) -> None:
        if self.session.in_transaction():
            self.session.execute(text("SELECT set_config('app.tenant_id', '', true)"))
        self.session.info.pop("geo_tenant_id", None)
        self.session.expire_all()


def get_geo_tenant_uow(session: SessionDep, tenant_context: CurrentTenant) -> Generator[GeoTenantUnitOfWork]:
    with GeoTenantUnitOfWork(session=session, tenant_id=tenant_context.tenant_id) as uow:
        yield uow


GeoTenantUowDep = Annotated[GeoTenantUnitOfWork, Depends(get_geo_tenant_uow)]


@event.listens_for(Session, "after_begin")
def set_geo_transaction_tenant(session: Session, transaction: Any, connection: Any) -> None:
    tenant_id = session.info.get("geo_tenant_id")
    if tenant_id is not None and not transaction.nested:
        connection.execute(text("SELECT set_config('app.tenant_id', :tenant_id, true)"), {"tenant_id": str(tenant_id)})


@event.listens_for(Session, "do_orm_execute")
def enforce_geo_query_scope(execute_state: Any) -> None:
    tenant_id = execute_state.session.info.get("geo_tenant_id")
    if tenant_id is None:
        return
    if execute_state.is_update or execute_state.is_delete:
        raise TenantScopeError("GEO UnitOfWork forbids ORM bulk DML")
    if execute_state.is_select:
        for model in GEO_TENANT_SCOPED_MODELS:
            execute_state.statement = execute_state.statement.options(
                with_loader_criteria(model, lambda entity: entity.tenant_id == tenant_id, include_aliases=True)
            )


@event.listens_for(Session, "before_flush")
def enforce_geo_write_scope(session: Session, _flush_context: Any, _instances: Any) -> None:
    tenant_id = session.info.get("geo_tenant_id")
    if tenant_id is None:
        return
    for entity in session.deleted:
        if isinstance(entity, GEO_APPEND_ONLY_MODELS):
            raise TenantScopeError("GEO answer snapshots are append-only")
    for entity in (*session.new, *session.dirty):
        if not isinstance(entity, GEO_TENANT_SCOPED_MODELS):
            continue
        if isinstance(entity, GEO_APPEND_ONLY_MODELS) and entity in session.dirty:
            raise TenantScopeError("GEO answer snapshots are append-only")
        if entity.tenant_id != tenant_id:
            raise TenantScopeError("GEO tenant_id does not match the active tenant")
        if entity in session.dirty and inspect(entity).attrs.tenant_id.history.has_changes():
            raise TenantScopeError("GEO tenant_id is immutable")
