"""Provider-neutral contracts; provider protocols stay outside the domain layer."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Protocol

from app.modules.geo_monitoring.domain.entities import CostStatus


@dataclass(frozen=True)
class ProviderCapabilities:
    supports_answer: bool | None = None
    supports_search_results: bool | None = None
    supports_answer_citations: bool | None = None
    supports_citation_spans: bool | None = None
    supports_forced_search: bool | None = None
    supports_domain_filter: bool | None = None
    supports_locale: bool | None = None
    supports_reported_usage: bool | None = None
    supports_idempotency_key: bool | None = None


@dataclass(frozen=True)
class ProviderRequest:
    prompt: str
    model_id: str | None = None
    locale: str | None = None
    region: str | None = None
    search_mode: str | None = None
    allowed_domains: tuple[str, ...] = ()
    max_search_results: int = 10
    max_output_tokens: int = 2048
    force_search: bool = True
    need_content: bool = False
    idempotency_key: str | None = None

    def __post_init__(self) -> None:
        if not self.prompt.strip():
            raise ValueError("Provider prompt or query is required")
        if not 1 <= self.max_search_results <= 50:
            raise ValueError("Maximum search results must be between 1 and 50")
        if len(self.allowed_domains) > 25 or any(
            not domain.strip() for domain in self.allowed_domains
        ):
            raise ValueError("At most 25 non-empty allowed domains may be supplied")
        if not 1 <= self.max_output_tokens <= 32768:
            raise ValueError("Maximum output tokens must be between 1 and 32768")


@dataclass(frozen=True)
class ProviderUsage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    search_count: int | None = None
    fetch_count: int | None = None
    cost_status: CostStatus = CostStatus.UNKNOWN
    cost_amount: Decimal | None = None
    currency: str | None = None
    pricing_version: str | None = None
    raw_details: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for value in (self.search_count, self.fetch_count):
            if value is not None and value < 0:
                raise ValueError("Provider operation counts cannot be negative")
        for value in (self.input_tokens, self.output_tokens, self.total_tokens):
            if value is not None and value < 0:
                raise ValueError("Provider token counts cannot be negative")
        if self.cost_amount is not None:
            if not self.cost_amount.is_finite() or self.cost_amount < 0:
                raise ValueError("Provider cost must be finite and non-negative")
        if self.cost_status is not CostStatus.UNKNOWN:
            if self.cost_amount is None or not self.currency:
                raise ValueError("Known provider cost requires amount and currency")


@dataclass(frozen=True)
class SearchResult:
    source_key: str
    url: str
    title: str | None = None
    snippet: str | None = None
    source_id: str | None = None
    published_at: str | None = None
    rank_score: float | None = None
    raw_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AnswerCitation:
    source_key: str
    marker: str
    answer_start: int | None = None
    answer_end: int | None = None
    raw_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class FetchedPage:
    source_key: str
    url: str
    title: str | None
    content: str
    raw_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ProviderResult:
    provider_code: str
    retrieval_provider: str | None
    generation_provider: str | None
    model_id: str | None
    answer_text: str | None
    search_queries: tuple[str, ...] = ()
    search_results: tuple[SearchResult, ...] = ()
    answer_citations: tuple[AnswerCitation, ...] = ()
    fetched_pages: tuple[FetchedPage, ...] = ()
    usage: ProviderUsage = field(default_factory=ProviderUsage)
    provider_request_id: str | None = None
    raw_response: dict[str, Any] = field(default_factory=dict)
    provider_metadata: dict[str, Any] = field(default_factory=dict)


class ProviderAdapter(Protocol):
    provider_code: str

    def capabilities(self) -> ProviderCapabilities: ...

    async def execute(
        self, request: ProviderRequest, *, timeout_seconds: float
    ) -> ProviderResult: ...


class SearchProviderAdapter(Protocol):
    provider_code: str

    def capabilities(self) -> ProviderCapabilities: ...

    async def search(
        self, request: ProviderRequest, *, timeout_seconds: float
    ) -> ProviderResult: ...


class FetchProviderAdapter(Protocol):
    provider_code: str

    async def fetch(
        self, result: SearchResult, *, timeout_seconds: float
    ) -> ProviderResult: ...
