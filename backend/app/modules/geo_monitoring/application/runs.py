"""Application use cases for tenant-owned monitoring runs."""

from dataclasses import dataclass
import uuid

from app.modules.geo_monitoring.domain.entities import (
    RunStatus,
    SampleStatus,
    SurfaceKind,
)
from app.modules.geo_monitoring.domain.policies import (
    require_run_transition,
    require_sample_transition,
)
from app.modules.geo_monitoring.infrastructure.models import (
    GeoMonitorRun,
    GeoMonitorSample,
)
from app.modules.geo_monitoring.infrastructure.run_repository import (
    GeoMonitorRunRepository,
)


class PromptVersionNotFoundError(Exception):
    """The requested immutable Prompt version is not owned by this tenant."""


class IdempotencyConflictError(Exception):
    """An idempotency key was reused with a different request."""


class RunStateConflictError(Exception):
    """A run cannot perform the requested lifecycle transition."""


@dataclass(frozen=True)
class MonitorSampleSpec:
    surface_kind: SurfaceKind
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

    def model_values(self) -> dict[str, str | None]:
        return {
            "surface_kind": self.surface_kind.value,
            "surface_id": self.surface_id,
            "retrieval_provider": self.retrieval_provider,
            "generation_provider": self.generation_provider,
            "model_id": self.model_id,
            "model_version": self.model_version,
            "protocol": self.protocol,
            "search_mode": self.search_mode,
            "region": self.region,
            "locale": self.locale,
            "sampling_method": self.sampling_method,
        }


class GeoMonitorRunService:
    def __init__(self, repository: GeoMonitorRunRepository) -> None:
        self.repository = repository

    def create_run(
        self,
        *,
        tenant_id: uuid.UUID,
        created_by: uuid.UUID,
        idempotency_key: str,
        prompt_version_id: uuid.UUID,
        requested_samples: int,
        surface_id: str,
        sampling_method: str,
        sample_spec: MonitorSampleSpec,
    ) -> tuple[GeoMonitorRun, list[GeoMonitorSample], bool]:
        self.repository.lock_idempotency_key(
            tenant_id=tenant_id, key=idempotency_key
        )
        existing = self.repository.get_by_idempotency_key(
            tenant_id=tenant_id, key=idempotency_key
        )
        if existing is not None:
            samples = self.repository.list_samples(
                tenant_id=tenant_id, run_id=existing.id
            )
            expected_values = sample_spec.model_values()
            same_request = (
                existing.created_by == created_by
                and existing.prompt_version_id == prompt_version_id
                and existing.requested_samples == requested_samples
                and existing.surface_id == surface_id
                and existing.sampling_method == sampling_method
                and len(samples) == requested_samples
                and all(
                    all(getattr(sample, key) == value for key, value in expected_values.items())
                    for sample in samples
                )
            )
            if not same_request:
                raise IdempotencyConflictError(
                    "Idempotency-Key was already used for a different request"
                )
            return existing, samples, False

        prompt = self.repository.get_prompt_version(
            tenant_id=tenant_id, prompt_version_id=prompt_version_id
        )
        if prompt is None:
            raise PromptVersionNotFoundError

        run = GeoMonitorRun(
            tenant_id=tenant_id,
            prompt_version_id=prompt.id,
            idempotency_key=idempotency_key,
            requested_samples=requested_samples,
            surface_id=surface_id,
            sampling_method=sampling_method,
            status=RunStatus.QUEUED,
            created_by=created_by,
        )
        samples = [
            GeoMonitorSample(
                tenant_id=tenant_id,
                run_id=run.id,
                sample_index=index,
                status=SampleStatus.QUEUED,
                **sample_spec.model_values(),
            )
            for index in range(1, requested_samples + 1)
        ]
        self.repository.add_run_with_samples(run, samples)
        return run, samples, True

    def get_run(
        self, *, tenant_id: uuid.UUID, run_id: uuid.UUID
    ) -> tuple[GeoMonitorRun, list[GeoMonitorSample]] | None:
        run = self.repository.get(tenant_id=tenant_id, run_id=run_id)
        if run is None:
            return None
        samples = self.repository.list_samples(
            tenant_id=tenant_id, run_id=run_id
        )
        return run, samples

    def cancel_run(
        self, *, tenant_id: uuid.UUID, run_id: uuid.UUID
    ) -> tuple[GeoMonitorRun, list[GeoMonitorSample]] | None:
        run = self.repository.get_for_update(
            tenant_id=tenant_id, run_id=run_id
        )
        if run is None:
            return None
        samples = self.repository.list_samples(
            tenant_id=tenant_id, run_id=run_id, for_update=True
        )
        current = RunStatus(run.status)
        if current is RunStatus.CANCELLED:
            return run, samples
        if current is not RunStatus.QUEUED:
            raise RunStateConflictError(
                "Only queued runs can be cancelled before provider dispatch"
            )

        require_run_transition(current, RunStatus.CANCELLED)
        for sample in samples:
            sample_status = SampleStatus(sample.status)
            if sample_status is not SampleStatus.QUEUED:
                raise RunStateConflictError(
                    "A run with leased or dispatched samples cannot be cancelled"
                )
            require_sample_transition(sample_status, SampleStatus.CANCELLED)
            sample.status = SampleStatus.CANCELLED
        run.status = RunStatus.CANCELLED
        self.repository.save_run(run)
        self.repository.save_samples(samples)
        return run, samples
