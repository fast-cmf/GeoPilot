import pytest

from app.modules.geo_monitoring.domain.entities import (
    EvidenceKind,
    RunStatus,
    SampleStatus,
)
from app.modules.geo_monitoring.domain.policies import (
    require_run_transition,
    require_sample_transition,
)


def test_normal_sample_lifecycle() -> None:
    require_sample_transition(SampleStatus.QUEUED, SampleStatus.LEASED)
    require_sample_transition(SampleStatus.LEASED, SampleStatus.RUNNING)
    require_sample_transition(SampleStatus.RUNNING, SampleStatus.SUCCEEDED)


def test_only_provider_answer_citation_counts() -> None:
    assert {
        kind for kind in EvidenceKind if kind.counts_as_provider_citation
    } == {EvidenceKind.PROVIDER_ANSWER_CITATION}


@pytest.mark.parametrize("target", [SampleStatus.QUEUED, SampleStatus.CANCELLED])
def test_lease_release_requires_confirmed_no_dispatch(target: SampleStatus) -> None:
    with pytest.raises(ValueError, match="confirmed not started"):
        require_sample_transition(SampleStatus.LEASED, target)
    require_sample_transition(
        SampleStatus.LEASED, target, dispatch_confirmed_not_started=True
    )


def test_retry_requires_confirmed_safety() -> None:
    with pytest.raises(ValueError, match="confirmed safety"):
        require_sample_transition(SampleStatus.RUNNING, SampleStatus.RETRY_WAIT)
    require_sample_transition(
        SampleStatus.RUNNING, SampleStatus.RETRY_WAIT, safe_to_retry=True
    )
    require_sample_transition(SampleStatus.RETRY_WAIT, SampleStatus.LEASED)


@pytest.mark.parametrize(
    "current",
    [
        SampleStatus.SUCCEEDED,
        SampleStatus.FAILED,
        SampleStatus.UNKNOWN_OUTCOME,
        SampleStatus.CANCELLED,
    ],
)
@pytest.mark.parametrize("target", list(SampleStatus))
def test_terminal_sample_cannot_be_redispatched(
    current: SampleStatus, target: SampleStatus
) -> None:
    with pytest.raises(ValueError, match="Invalid sample transition"):
        require_sample_transition(current, target, safe_to_retry=True)


def test_ambiguous_dispatch_cannot_be_requeued() -> None:
    require_sample_transition(SampleStatus.RUNNING, SampleStatus.UNKNOWN_OUTCOME)
    with pytest.raises(ValueError, match="Invalid sample transition"):
        require_sample_transition(SampleStatus.RUNNING, SampleStatus.QUEUED)
    with pytest.raises(ValueError, match="Invalid sample transition"):
        require_sample_transition(SampleStatus.RUNNING, SampleStatus.CANCELLED)


def test_run_lifecycle_rejects_terminal_and_unsafe_transitions() -> None:
    require_run_transition(RunStatus.QUEUED, RunStatus.RUNNING)
    require_run_transition(RunStatus.QUEUED, RunStatus.CANCELLED)
    require_run_transition(RunStatus.RUNNING, RunStatus.SUCCEEDED)
    require_run_transition(RunStatus.RUNNING, RunStatus.PARTIAL)
    with pytest.raises(ValueError, match="Invalid run transition"):
        require_run_transition(RunStatus.SUCCEEDED, RunStatus.RUNNING)
    with pytest.raises(ValueError, match="Invalid run transition"):
        require_run_transition(RunStatus.CANCELLED, RunStatus.QUEUED)
