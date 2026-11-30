"""Conservative sample state transitions; persistence must enforce them atomically."""

from app.modules.geo_monitoring.domain.entities import RunStatus, SampleStatus

_ALLOWED_TRANSITIONS: dict[SampleStatus, frozenset[SampleStatus]] = {
    SampleStatus.QUEUED: frozenset({SampleStatus.LEASED, SampleStatus.CANCELLED}),
    SampleStatus.LEASED: frozenset({
        SampleStatus.RUNNING,
        SampleStatus.QUEUED,
        SampleStatus.CANCELLED,
    }),
    SampleStatus.RUNNING: frozenset({
        SampleStatus.SUCCEEDED,
        SampleStatus.RETRY_WAIT,
        SampleStatus.FAILED,
        SampleStatus.UNKNOWN_OUTCOME,
    }),
    SampleStatus.RETRY_WAIT: frozenset({
        SampleStatus.LEASED,
        SampleStatus.CANCELLED,
    }),
    SampleStatus.SUCCEEDED: frozenset(),
    SampleStatus.FAILED: frozenset(),
    SampleStatus.UNKNOWN_OUTCOME: frozenset(),
    SampleStatus.CANCELLED: frozenset(),
}


def require_sample_transition(
    current: SampleStatus,
    target: SampleStatus,
    *,
    safe_to_retry: bool = False,
    dispatch_confirmed_not_started: bool = False,
) -> None:
    """Reject unsafe re-dispatch; caller must establish the retry conditions.

    A leased sample may return to queued only if dispatch has not started.
    A running sample may enter retry_wait only with confirmed retry safety.
    An ambiguous dispatch ends in unknown_outcome, not an automatic retry.
    """
    if target not in _ALLOWED_TRANSITIONS[current]:
        raise ValueError(f"Invalid sample transition: {current} -> {target}")
    if current is SampleStatus.LEASED and target in {
        SampleStatus.QUEUED, SampleStatus.CANCELLED
    } and not dispatch_confirmed_not_started:
        raise ValueError("Dispatch must be confirmed not started")
    if target is SampleStatus.RETRY_WAIT and not safe_to_retry:
        raise ValueError("Retry requires confirmed safety")


_ALLOWED_RUN_TRANSITIONS: dict[RunStatus, frozenset[RunStatus]] = {
    RunStatus.QUEUED: frozenset({RunStatus.RUNNING, RunStatus.CANCELLED}),
    RunStatus.RUNNING: frozenset({
        RunStatus.SUCCEEDED,
        RunStatus.PARTIAL,
        RunStatus.FAILED,
        RunStatus.CANCELLED,
    }),
    RunStatus.SUCCEEDED: frozenset(),
    RunStatus.PARTIAL: frozenset(),
    RunStatus.FAILED: frozenset(),
    RunStatus.CANCELLED: frozenset(),
}


def require_run_transition(current: RunStatus, target: RunStatus) -> None:
    """Reject invalid run lifecycle transitions."""
    if target not in _ALLOWED_RUN_TRANSITIONS[current]:
        raise ValueError(f"Invalid run transition: {current} -> {target}")
