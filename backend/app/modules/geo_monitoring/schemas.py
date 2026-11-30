"""Stable request and response schemas for GEO Prompt APIs."""

from datetime import datetime
import re
import uuid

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
