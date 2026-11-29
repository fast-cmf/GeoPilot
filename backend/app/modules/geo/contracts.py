import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, SecretStr

ProviderCode = Literal["openai", "anthropic", "google", "perplexity", "deepseek"]


class GeoBrandCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    website_url: HttpUrl | None = None
    industry: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=4000)
    aliases: list[str] = Field(default_factory=list, max_length=50)


class GeoBrandUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    website_url: HttpUrl | None = None
    industry: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=4000)
    aliases: list[str] | None = Field(default=None, max_length=50)
    is_active: bool | None = None


class GeoBrandPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    tenant_id: uuid.UUID
    name: str
    website_url: str | None = None
    industry: str | None = None
    description: str | None = None
    aliases: list[str]
    is_active: bool
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


class GeoBrandPage(BaseModel):
    items: list[GeoBrandPublic]
    total: int
    page: int
    page_size: int


class GeoCompetitorCreate(BaseModel):
    brand_id: uuid.UUID
    name: str = Field(min_length=1, max_length=160)
    website_url: HttpUrl | None = None
    description: str | None = Field(default=None, max_length=2000)


class GeoCompetitorUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    website_url: HttpUrl | None = None
    description: str | None = Field(default=None, max_length=2000)
    is_active: bool | None = None


class GeoCompetitorPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    tenant_id: uuid.UUID
    brand_id: uuid.UUID
    name: str
    website_url: str | None = None
    description: str | None = None
    is_active: bool
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


class GeoCompetitorPage(BaseModel):
    items: list[GeoCompetitorPublic]
    total: int
    page: int
    page_size: int


class GeoPromptCreate(BaseModel):
    brand_id: uuid.UUID
    prompt_text: str = Field(min_length=1, max_length=2000)
    topic: str | None = Field(default=None, max_length=120)
    intent: str = Field(default="informational", max_length=40)
    locale: str = Field(default="zh-CN", max_length=20)
    country_code: str = Field(default="CN", min_length=2, max_length=2)
    frequency_hours: int = Field(default=24, ge=1, le=168)


class GeoPromptUpdate(BaseModel):
    prompt_text: str | None = Field(default=None, min_length=1, max_length=2000)
    topic: str | None = Field(default=None, max_length=120)
    intent: str | None = Field(default=None, max_length=40)
    locale: str | None = Field(default=None, max_length=20)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    frequency_hours: int | None = Field(default=None, ge=1, le=168)
    is_enabled: bool | None = None


class GeoPromptPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    tenant_id: uuid.UUID
    brand_id: uuid.UUID
    prompt_text: str
    topic: str | None = None
    intent: str
    locale: str
    country_code: str
    frequency_hours: int
    is_enabled: bool
    next_run_at: datetime | None = None
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


class GeoPromptPage(BaseModel):
    items: list[GeoPromptPublic]
    total: int
    page: int
    page_size: int


class GeoProviderConnectionCreate(BaseModel):
    provider_code: ProviderCode
    model_name: str = Field(min_length=1, max_length=120)
    display_name: str | None = Field(default=None, max_length=160)
    api_key: SecretStr = Field(min_length=8, max_length=2048)


class GeoProviderConnectionUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=160)
    api_key: SecretStr | None = Field(default=None, min_length=8, max_length=2048)
    is_enabled: bool | None = None


class GeoProviderConnectionPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    tenant_id: uuid.UUID
    provider_code: str
    model_name: str
    display_name: str
    api_key_hint: str
    is_enabled: bool
    last_tested_at: datetime | None = None
    last_test_status: str | None = None
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


class GeoProviderConnectionPage(BaseModel):
    items: list[GeoProviderConnectionPublic]
    total: int
    page: int
    page_size: int


class GeoProviderCatalogEntry(BaseModel):
    code: ProviderCode
    name: str
    api_family: str


class GeoMonitoringRunPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    tenant_id: uuid.UUID
    brand_id: uuid.UUID
    status: str
    trigger_source: str
    prompt_count: int
    provider_count: int
    total_queries: int
    completed_queries: int
    failed_queries: int
    total_prompt_tokens: int
    total_completion_tokens: int
    estimated_cost_usd: Decimal
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_summary: str | None = None
    created_by: uuid.UUID
    created_at: datetime


class GeoMonitoringRunPage(BaseModel):
    items: list[GeoMonitoringRunPublic]
    total: int
    page: int
    page_size: int


class GeoAnswerSnapshotPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    run_id: uuid.UUID
    brand_id: uuid.UUID
    prompt_id: uuid.UUID
    provider_connection_id: uuid.UUID
    provider_code: str
    model_name: str
    answer_text: str
    brand_mentioned: bool
    mention_position: int | None = None
    sentiment: str
    cited_sources: list[dict[str, Any]]
    prompt_tokens: int
    completion_tokens: int
    estimated_cost_usd: Decimal
    latency_ms: int | None = None
    captured_at: datetime


class GeoAnswerSnapshotPage(BaseModel):
    items: list[GeoAnswerSnapshotPublic]
    total: int
    page: int
    page_size: int


class GeoDashboardPublic(BaseModel):
    brand_count: int
    competitor_count: int
    active_prompt_count: int
    enabled_provider_count: int
    run_count: int
    answer_count: int
    brand_mention_rate: float
    latest_run: GeoMonitoringRunPublic | None = None
