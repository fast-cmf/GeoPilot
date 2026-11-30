"""GEO persistence contract; not assembled until its migration and RLS are ready."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Numeric,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.core.clock import get_datetime_utc
from app.modules.contracts import TenantOwned
from app.modules.geo_monitoring.domain.entities import (
    CostStatus,
    RunStatus,
    SampleStatus,
)


class GeoTenantRow(SQLModel, TenantOwned):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    tenant_id: uuid.UUID = Field(foreign_key="tenant.id")
    created_at: datetime = Field(
        default_factory=get_datetime_utc, sa_type=DateTime(timezone=True)
    )


class GeoPrompt(GeoTenantRow, table=True):
    __tablename__ = "prompt"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_geo_prompt_tenant_id"),
        UniqueConstraint(
            "tenant_id", "prompt_key", "version", name="uq_geo_prompt_version"
        ),
        CheckConstraint("version > 0", name="ck_geo_prompt_version"),
        CheckConstraint("length(trim(text)) > 0", name="ck_geo_prompt_text"),
        {"schema": "geo"},
    )

    prompt_key: uuid.UUID = Field(default_factory=uuid.uuid4)
    version: int = Field(default=1)
    text: str = Field()
    locale: str = Field(max_length=35)
    is_active: bool = Field(default=True)


class GeoMonitorRun(GeoTenantRow, table=True):
    __tablename__ = "monitor_run"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_geo_run_tenant_id"),
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_geo_run_idempotency"),
        ForeignKeyConstraint(
            ["tenant_id", "prompt_version_id"], ["geo.prompt.tenant_id", "geo.prompt.id"],
            name="fk_geo_run_prompt_tenant",
        ),
        CheckConstraint("requested_samples > 0", name="ck_geo_run_sample_count"),
        CheckConstraint(
            "status IN ('queued','running','succeeded','partial','failed','cancelled')",
            name="ck_geo_run_status",
        ),
        Index("ix_geo_run_tenant_created", "tenant_id", "created_at"),
        {"schema": "geo"},
    )

    prompt_version_id: uuid.UUID
    idempotency_key: str = Field(max_length=128)
    requested_samples: int
    surface_id: str = Field(max_length=100)
    sampling_method: str = Field(max_length=64)
    status: str = Field(default=RunStatus.QUEUED, max_length=24)
    created_by: uuid.UUID | None = None


class GeoMonitorSample(GeoTenantRow, table=True):
    __tablename__ = "monitor_sample"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_geo_sample_tenant_id"),
        UniqueConstraint("tenant_id", "run_id", "sample_index", name="uq_geo_sample_number"),
        ForeignKeyConstraint(
            ["tenant_id", "run_id"], ["geo.monitor_run.tenant_id", "geo.monitor_run.id"],
            name="fk_geo_sample_run_tenant",
        ),
        CheckConstraint("sample_index > 0", name="ck_geo_sample_number"),
        CheckConstraint(
            "surface_kind IN ('model_grounded_api','search_results_api',"
            "'consumer_surface_sample')", name="ck_geo_sample_surface",
        ),
        CheckConstraint(
            "status IN ('queued','leased','running','succeeded','retry_wait',"
            "'failed','unknown_outcome','cancelled')", name="ck_geo_sample_status",
        ),
        CheckConstraint(
            "(lease_owner IS NULL) = (lease_expires_at IS NULL)",
            name="ck_geo_sample_lease_pair",
        ),
        Index("ix_geo_sample_claim", "tenant_id", "status", "next_attempt_at"),
        {"schema": "geo"},
    )

    run_id: uuid.UUID
    sample_index: int
    surface_kind: str = Field(max_length=32)
    surface_id: str = Field(max_length=100)
    retrieval_provider: str | None = Field(default=None, max_length=64)
    generation_provider: str | None = Field(default=None, max_length=64)
    model_id: str | None = Field(default=None, max_length=128)
    model_version: str | None = Field(default=None, max_length=128)
    protocol: str = Field(max_length=64)
    search_mode: str | None = Field(default=None, max_length=64)
    region: str | None = Field(default=None, max_length=64)
    locale: str = Field(max_length=35)
    sampling_method: str = Field(max_length=64)
    status: str = Field(default=SampleStatus.QUEUED, max_length=24)
    lease_owner: str | None = Field(default=None, max_length=128)
    lease_expires_at: datetime | None = Field(
        default=None, sa_type=DateTime(timezone=True)
    )
    next_attempt_at: datetime | None = Field(
        default=None, sa_type=DateTime(timezone=True)
    )
    started_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    finished_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    answer_text: str | None = None
    parser_version: str | None = Field(default=None, max_length=64)


class GeoProviderAttempt(GeoTenantRow, table=True):
    __tablename__ = "provider_attempt"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_geo_attempt_tenant_id"),
        UniqueConstraint(
            "tenant_id", "sample_id", "attempt_no", name="uq_geo_attempt_number"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "sample_id"],
            ["geo.monitor_sample.tenant_id", "geo.monitor_sample.id"],
            name="fk_geo_attempt_sample_tenant",
        ),
        CheckConstraint("attempt_no > 0", name="ck_geo_attempt_number"),
        CheckConstraint("duration_ms >= 0", name="ck_geo_attempt_duration"),
        CheckConstraint(
            "cost_status IN ('reported','estimated','unknown')", name="ck_geo_attempt_cost_status"
        ),
        CheckConstraint(
            "(cost_status = 'unknown' AND cost_amount IS NULL) OR "
            "(cost_status IN ('reported','estimated') AND cost_amount IS NOT NULL "
            "AND cost_amount >= 0 AND currency IS NOT NULL)",
            name="ck_geo_attempt_cost_value",
        ),
        {"schema": "geo"},
    )

    sample_id: uuid.UUID
    attempt_no: int
    provider_request_id: str | None = Field(default=None, max_length=255)
    http_status: int | None = None
    error_code: str | None = Field(default=None, max_length=100)
    duration_ms: int | None = None
    usage: dict[str, Any] | None = Field(default=None, sa_type=JSONB)
    cost_status: str = Field(default=CostStatus.UNKNOWN, max_length=16)
    cost_amount: Decimal | None = Field(default=None, sa_type=Numeric(20, 8))
    currency: str | None = Field(default=None, max_length=3)
    pricing_version: str | None = Field(default=None, max_length=64)
    raw_response: dict[str, Any] | None = Field(default=None, sa_type=JSONB)


class GeoEvidence(GeoTenantRow, table=True):
    __tablename__ = "evidence"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_geo_evidence_tenant_id"),
        UniqueConstraint(
            "tenant_id", "sample_id", "evidence_kind", "source_key",
            name="uq_geo_evidence_source",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "sample_id"],
            ["geo.monitor_sample.tenant_id", "geo.monitor_sample.id"],
            name="fk_geo_evidence_sample_tenant",
        ),
        CheckConstraint(
            "evidence_kind IN ('provider_search_result','provider_answer_citation',"
            "'text_extracted_url','manual_observation')", name="ck_geo_evidence_kind",
        ),
        CheckConstraint(
            "(answer_start IS NULL AND answer_end IS NULL) OR "
            "(answer_start IS NOT NULL AND answer_end IS NOT NULL "
            "AND answer_start >= 0 AND answer_end > answer_start "
            "AND evidence_kind = 'provider_answer_citation')",
            name="ck_geo_evidence_span",
        ),
        CheckConstraint("position > 0", name="ck_geo_evidence_position"),
        {"schema": "geo"},
    )

    sample_id: uuid.UUID
    evidence_kind: str = Field(max_length=40)
    source_key: str = Field(max_length=128)
    url: str | None = None
    normalized_url: str | None = None
    domain: str | None = Field(default=None, max_length=253)
    title: str | None = None
    snippet: str | None = None
    answer_start: int | None = None
    answer_end: int | None = None
    position: int | None = None
    raw_metadata: dict[str, Any] | None = Field(default=None, sa_type=JSONB)


GEO_TENANT_MODELS = (
    GeoPrompt,
    GeoMonitorRun,
    GeoMonitorSample,
    GeoProviderAttempt,
    GeoEvidence,
)
