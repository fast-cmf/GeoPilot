"""Stable provider error classifications; never include credentials or raw bodies."""

from __future__ import annotations

from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import NoReturn

import httpx


class ProviderError(RuntimeError):
    def __init__(
        self,
        code: str,
        *,
        status_code: int | None = None,
        retryable: bool = False,
        outcome_unknown: bool = False,
        retry_after_seconds: float | None = None,
    ) -> None:
        super().__init__(code)
        self.code = code
        self.status_code = status_code
        self.retryable = retryable
        self.outcome_unknown = outcome_unknown
        self.retry_after_seconds = retry_after_seconds


class ProviderProtocolError(ProviderError):
    def __init__(self, code: str = "PROVIDER_INVALID_RESPONSE") -> None:
        super().__init__(code)


def parse_retry_after(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
        except (TypeError, ValueError, OverflowError):
            return None
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=UTC)
        return max(0.0, (retry_at - datetime.now(UTC)).total_seconds())


def raise_for_provider_response(
    response: httpx.Response,
    *,
    read_only_retry_safe: bool = False,
) -> None:
    if response.is_success:
        return
    status_code = response.status_code
    retryable = status_code in {408, 429, 500, 502, 503, 504}
    outcome_unknown = status_code in {408, 500, 502, 503, 504}
    if read_only_retry_safe:
        outcome_unknown = False
    raise ProviderError(
        f"PROVIDER_HTTP_{status_code}",
        status_code=status_code,
        retryable=retryable,
        outcome_unknown=outcome_unknown,
        retry_after_seconds=parse_retry_after(
            response.headers.get("Retry-After")
        ),
    )


def raise_for_transport_error(
    exc: httpx.TransportError,
    *,
    read_only_retry_safe: bool = False,
) -> NoReturn:
    if isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)):
        raise ProviderError(
            "PROVIDER_CONNECTION_FAILED",
            retryable=True,
            outcome_unknown=False,
        ) from exc
    if isinstance(exc, httpx.TimeoutException):
        raise ProviderError(
            "PROVIDER_TIMEOUT",
            retryable=read_only_retry_safe,
            outcome_unknown=not read_only_retry_safe,
        ) from exc
    raise ProviderError(
        "PROVIDER_TRANSPORT_FAILED",
        retryable=read_only_retry_safe,
        outcome_unknown=not read_only_retry_safe,
    ) from exc
