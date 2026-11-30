"""Tenant-explicit persistence operations for monitoring runs and samples."""

import uuid

from sqlalchemy import func, text
from sqlmodel import Session, col, select

from app.modules.geo_monitoring.infrastructure.models import (
    GeoMonitorRun,
    GeoMonitorSample,
    GeoPrompt,
)


class GeoMonitorRunRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def lock_idempotency_key(self, *, tenant_id: uuid.UUID, key: str) -> None:
        lock_key = f"geo-run:{tenant_id}:{key}"
        self.session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
            {"lock_key": lock_key},
        )

    def get_prompt_version(
        self, *, tenant_id: uuid.UUID, prompt_version_id: uuid.UUID
    ) -> GeoPrompt | None:
        statement = select(GeoPrompt).where(
            GeoPrompt.tenant_id == tenant_id,
            GeoPrompt.id == prompt_version_id,
        )
        return self.session.exec(statement).first()

    def get_by_idempotency_key(
        self, *, tenant_id: uuid.UUID, key: str
    ) -> GeoMonitorRun | None:
        statement = select(GeoMonitorRun).where(
            GeoMonitorRun.tenant_id == tenant_id,
            GeoMonitorRun.idempotency_key == key,
        )
        return self.session.exec(statement).first()

    def get_for_update(
        self, *, tenant_id: uuid.UUID, run_id: uuid.UUID
    ) -> GeoMonitorRun | None:
        statement = (
            select(GeoMonitorRun)
            .where(
                GeoMonitorRun.tenant_id == tenant_id,
                GeoMonitorRun.id == run_id,
            )
            .with_for_update()
        )
        return self.session.exec(statement).first()

    def get(
        self, *, tenant_id: uuid.UUID, run_id: uuid.UUID
    ) -> GeoMonitorRun | None:
        statement = select(GeoMonitorRun).where(
            GeoMonitorRun.tenant_id == tenant_id,
            GeoMonitorRun.id == run_id,
        )
        return self.session.exec(statement).first()

    def add_run_with_samples(
        self, run: GeoMonitorRun, samples: list[GeoMonitorSample]
    ) -> None:
        self.session.add(run)
        self.session.add_all(samples)
        self.session.flush()

    def list_samples(
        self, *, tenant_id: uuid.UUID, run_id: uuid.UUID, for_update: bool = False
    ) -> list[GeoMonitorSample]:
        statement = (
            select(GeoMonitorSample)
            .where(
                GeoMonitorSample.tenant_id == tenant_id,
                GeoMonitorSample.run_id == run_id,
            )
            .order_by(col(GeoMonitorSample.sample_index))
        )
        if for_update:
            statement = statement.with_for_update()
        return list(self.session.exec(statement).all())

    def save_run(self, run: GeoMonitorRun) -> None:
        self.session.add(run)

    def save_samples(self, samples: list[GeoMonitorSample]) -> None:
        self.session.add_all(samples)

    def list_runs(
        self, *, tenant_id: uuid.UUID, page: int, page_size: int
    ) -> tuple[list[GeoMonitorRun], int]:
        filters = [GeoMonitorRun.tenant_id == tenant_id]
        total = self.session.exec(
            select(func.count()).select_from(GeoMonitorRun).where(*filters)
        ).one()
        statement = (
            select(GeoMonitorRun)
            .where(*filters)
            .order_by(
                col(GeoMonitorRun.created_at).desc(),
                col(GeoMonitorRun.id).desc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(self.session.exec(statement).all()), int(total)
