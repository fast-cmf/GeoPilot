"""Stable request and response schemas for GEO Prompt APIs."""

import re
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class GeoPromptInput(BaseModel):
    text: str = Field(min_length=1, max_length=8000)
    locale: str = Field(default="zh-CN", min_length=2, max_length=35)

    @field_validator("text")
    @classmethod
    def normalize_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Prompt text must not be blank")
        return normalized

    @field_validator("locale")
    @classmethod
    def validate_locale(cls, value: str) -> str:
        normalized = value.strip()
        if not re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", normalized):
            raise ValueError("Locale must be a valid language tag")
        return normalized


class GeoPromptPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    prompt_key: uuid.UUID
    version: int
    text: str
    locale: str
    is_active: bool
    created_at: datetime


class GeoPromptPage(BaseModel):
    items: list[GeoPromptPublic]
    total: int
    page: int
    page_size: int


from app.modules.geo_monitoring.domain.entities import SurfaceKind


class GeoMonitorRunCreate(BaseModel):
    prompt_version_id: uuid.UUID
    requested_samples: int = Field(default=3, ge=1, le=20)
    surface_kind: SurfaceKind
    surface_id: str = Field(min_length=1, max_length=100)
    retrieval_provider: str | None = Field(default=None, max_length=64)
    generation_provider: str | None = Field(default=None, max_length=64)
    model_id: str | None = Field(default=None, max_length=128)
    model_version: str | None = Field(default=None, max_length=128)
    protocol: str = Field(min_length=1, max_length=64)
    search_mode: str | None = Field(default=None, max_length=64)
    region: str | None = Field(default=None, max_length=64)
    locale: str = Field(default="zh-CN", min_length=2, max_length=35)
    sampling_method: str = Field(default="replicated", min_length=1, max_length=64)

    @field_validator(
        "surface_id",
        "protocol",
        "sampling_method",
        "retrieval_provider",
        "generation_provider",
        "model_id",
        "model_version",
        "search_mode",
        "region",
        "locale",
    )
    @classmethod
    def normalize_optional_strings(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Value must not be blank")
        return normalized

    @field_validator("locale")
    @classmethod
    def validate_locale(cls, value: str) -> str:
        if not re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", value):
            raise ValueError("Locale must be a valid language tag")
        return value


class GeoMonitorRunPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    prompt_version_id: uuid.UUID
    requested_samples: int
    surface_id: str
    sampling_method: str
    status: str
    created_at: datetime


class GeoMonitorSamplePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sample_index: int
    surface_kind: str
    surface_id: str
    retrieval_provider: str | None
    generation_provider: str | None
    model_id: str | None
    model_version: str | None
    protocol: str
    search_mode: str | None
    region: str | None
    locale: str
    sampling_method: str
    status: str
    started_at: datetime | None
    finished_at: datetime | None


class GeoMonitorRunDetail(GeoMonitorRunPublic):
    samples: list[GeoMonitorSamplePublic]


class GeoMonitorRunPage(BaseModel):
    items: list[GeoMonitorRunPublic]
    total: int
    page: int
    page_size: int
