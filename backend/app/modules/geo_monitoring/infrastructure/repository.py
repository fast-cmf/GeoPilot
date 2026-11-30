"""Tenant-explicit persistence operations for GEO prompts."""

import uuid

from sqlalchemy import func, text
from sqlmodel import Session, col, select

from app.modules.geo_monitoring.infrastructure.models import GeoPrompt


class GeoPromptRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, prompt: GeoPrompt) -> GeoPrompt:
        self.session.add(prompt)
        self.session.flush()
        return prompt

    def save(self, prompt: GeoPrompt) -> GeoPrompt:
        self.session.add(prompt)
        return prompt

    def lock_prompt_key(
        self, *, tenant_id: uuid.UUID, prompt_key: uuid.UUID
    ) -> None:
        # Serialize version creation/deactivation for this tenant-owned prompt.
        lock_key = f"geo-prompt:{tenant_id}:{prompt_key}"
        self.session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
            {"lock_key": lock_key},
        )

    def get_versions_for_update(
        self, *, tenant_id: uuid.UUID, prompt_key: uuid.UUID
    ) -> list[GeoPrompt]:
        statement = (
            select(GeoPrompt)
            .where(
                GeoPrompt.tenant_id == tenant_id,
                GeoPrompt.prompt_key == prompt_key,
            )
            .order_by(col(GeoPrompt.version))
            .with_for_update()
        )
        return list(self.session.exec(statement).all())

    def get_latest(
        self, *, tenant_id: uuid.UUID, prompt_key: uuid.UUID
    ) -> GeoPrompt | None:
        statement = (
            select(GeoPrompt)
            .where(
                GeoPrompt.tenant_id == tenant_id,
                GeoPrompt.prompt_key == prompt_key,
            )
            .order_by(col(GeoPrompt.version).desc())
            .limit(1)
        )
        return self.session.exec(statement).first()

    def list_versions(
        self, *, tenant_id: uuid.UUID, prompt_key: uuid.UUID
    ) -> list[GeoPrompt]:
        statement = (
            select(GeoPrompt)
            .where(
                GeoPrompt.tenant_id == tenant_id,
                GeoPrompt.prompt_key == prompt_key,
            )
            .order_by(col(GeoPrompt.version).desc())
        )
        return list(self.session.exec(statement).all())

    def list_active(
        self,
        *,
        tenant_id: uuid.UUID,
        page: int,
        page_size: int,
        search: str | None = None,
    ) -> tuple[list[GeoPrompt], int]:
        filters = [
            GeoPrompt.tenant_id == tenant_id,
            GeoPrompt.is_active.is_(True),
        ]
        normalized_search = search.strip() if search else ""
        if normalized_search:
            filters.append(GeoPrompt.text.ilike(f"%{normalized_search}%"))

        total = self.session.exec(
            select(func.count()).select_from(GeoPrompt).where(*filters)
        ).one()
        statement = (
            select(GeoPrompt)
            .where(*filters)
            .order_by(col(GeoPrompt.created_at).desc(), col(GeoPrompt.version).desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(self.session.exec(statement).all()), int(total)
