"""Stable vocabulary for monitoring samples, evidence and cost."""

from enum import StrEnum


class SurfaceKind(StrEnum):
    MODEL_GROUNDED_API = "model_grounded_api"
    SEARCH_RESULTS_API = "search_results_api"
    CONSUMER_SURFACE_SAMPLE = "consumer_surface_sample"


class RunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    PARTIAL = "partial"
    FAILED = "failed"
    CANCELLED = "cancelled"


class SampleStatus(StrEnum):
    QUEUED = "queued"
    LEASED = "leased"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    RETRY_WAIT = "retry_wait"
    FAILED = "failed"
    UNKNOWN_OUTCOME = "unknown_outcome"
    CANCELLED = "cancelled"


class EvidenceKind(StrEnum):
    PROVIDER_SEARCH_RESULT = "provider_search_result"
    PROVIDER_ANSWER_CITATION = "provider_answer_citation"
    TEXT_EXTRACTED_URL = "text_extracted_url"
    MANUAL_OBSERVATION = "manual_observation"

    @property
    def counts_as_provider_citation(self) -> bool:
        return self is EvidenceKind.PROVIDER_ANSWER_CITATION


class CostStatus(StrEnum):
    REPORTED = "reported"
    ESTIMATED = "estimated"
    UNKNOWN = "unknown"
