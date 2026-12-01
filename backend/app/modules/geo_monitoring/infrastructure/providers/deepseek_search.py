"""DeepSeek Search and provider-managed Fetch API adapters."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import httpx

from app.modules.geo_monitoring.infrastructure.providers.contracts import (
    FetchedPage,
    ProviderCapabilities,
    ProviderRequest,
    ProviderResult,
    ProviderUsage,
    SearchResult,
)
from app.modules.geo_monitoring.infrastructure.providers.errors import (
    ProviderProtocolError,
    raise_for_provider_response,
    raise_for_transport_error,
)
from app.modules.geo_monitoring.infrastructure.providers.normalization import (
    build_search_result,
    normalize_domain,
    validate_provider_fetch_url,
)


@dataclass(frozen=True)
class DeepSeekConfig:
    api_key: str = field(repr=False)
    base_url: str = "https://api.deepseek.com"

    def __post_init__(self) -> None:
        if not self.api_key.strip():
            raise ValueError("DeepSeek API key is required")
        if self.base_url.rstrip("/") != "https://api.deepseek.com":
            raise ValueError("DeepSeek endpoint must use the official HTTPS API")


class DeepSeekSearchAdapter:
    provider_code = "deepseek_search"

    def __init__(
        self,
        config: DeepSeekConfig,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.config = config
        self._transport = transport

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            supports_answer=False,
            supports_search_results=True,
            supports_answer_citations=False,
            supports_citation_spans=False,
            supports_forced_search=True,
            supports_domain_filter=True,
            supports_locale=True,
            supports_reported_usage=False,
            supports_idempotency_key=None,
        )

    async def search(
        self, request: ProviderRequest, *, timeout_seconds: float
    ) -> ProviderResult:
        original_query = request.prompt.strip()
        query = original_query
        if request.allowed_domains:
            domains = tuple(
                dict.fromkeys(
                    normalize_domain(domain) for domain in request.allowed_domains
                )
            )
            query = f"{query} {' OR '.join(f'site:{domain}' for domain in domains)}"
        if request.locale:
            language = request.locale.split("-", 1)[0].lower()
            if not re.fullmatch(r"[a-z]{2,3}", language):
                raise ValueError("DeepSeek locale must start with a language code")
            query = f"{query} lang:{language}"
        if len(query) > 128:
            raise ValueError("DeepSeek filtered search query must contain at most 128 characters")
        if not 1 <= request.max_search_results <= 50:
            raise ValueError("DeepSeek result count must be between 1 and 50")
        payload = {
            "query": query,
            "count": request.max_search_results,
            "need_content": request.need_content,
            "ori_question": original_query,
        }
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(
                timeout=timeout_seconds, transport=self._transport
            ) as client:
                response = await client.post(
                    f"{self.config.base_url.rstrip('/')}/v1/tools/search",
                    json=payload,
                    headers=headers,
                )
        except httpx.TransportError as exc:
            raise_for_transport_error(exc, read_only_retry_safe=True)
        raise_for_provider_response(response, read_only_retry_safe=True)
        try:
            data = response.json()
        except ValueError as exc:
            raise ProviderProtocolError("DEEPSEEK_SEARCH_INVALID_JSON") from exc
        if not isinstance(data, dict) or not isinstance(data.get("results"), list):
            raise ProviderProtocolError("DEEPSEEK_SEARCH_INVALID_RESPONSE")

        results: list[SearchResult] = []
        for item in data["results"]:
            if not isinstance(item, dict) or not item.get("url"):
                continue
            results.append(
                build_search_result(
                    provider_code=self.provider_code,
                    url=str(item["url"]),
                    title=item.get("title"),
                    snippet=item.get("snippet") or item.get("summary"),
                    published_at=item.get("date"),
                    rank_score=item.get("rerank_score"),
                    raw_metadata=item,
                )
            )
        return ProviderResult(
            provider_code=self.provider_code,
            retrieval_provider="deepseek",
            generation_provider=None,
            model_id=None,
            answer_text=None,
            search_queries=(query,),
            search_results=tuple(results),
            usage=ProviderUsage(
                search_count=1,
                raw_details={"billable_successful_search": bool(results)},
            ),
            provider_request_id=response.headers.get("X-Request-Id"),
            raw_response=data,
            provider_metadata={"result_count": len(results)},
        )


class DeepSeekFetchAdapter:
    provider_code = "deepseek_fetch"

    def __init__(
        self,
        config: DeepSeekConfig,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.config = config
        self._transport = transport

    async def fetch(
        self, result: SearchResult, *, timeout_seconds: float
    ) -> ProviderResult:
        if not result.source_key.startswith("deepseek_search:"):
            raise ValueError("DeepSeek Fetch requires a DeepSeek Search result")
        url = validate_provider_fetch_url(result.url)
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(
                timeout=timeout_seconds, transport=self._transport
            ) as client:
                response = await client.post(
                    f"{self.config.base_url.rstrip('/')}/v1/tools/fetch",
                    json={"url": url},
                    headers=headers,
                )
        except httpx.TransportError as exc:
            raise_for_transport_error(exc, read_only_retry_safe=True)
        raise_for_provider_response(response, read_only_retry_safe=True)
        try:
            data = response.json()
        except ValueError as exc:
            raise ProviderProtocolError("DEEPSEEK_FETCH_INVALID_JSON") from exc
        if (
            not isinstance(data, dict)
            or not isinstance(data.get("content"), str)
            or not data["content"].strip()
        ):
            raise ProviderProtocolError("DEEPSEEK_FETCH_EMPTY_CONTENT")
        page = FetchedPage(
            source_key=result.source_key,
            url=url,
            title=data.get("title") if isinstance(data.get("title"), str) else None,
            content=data["content"],
            raw_metadata=data,
        )
        return ProviderResult(
            provider_code=self.provider_code,
            retrieval_provider="deepseek",
            generation_provider=None,
            model_id=None,
            answer_text=None,
            fetched_pages=(page,),
            usage=ProviderUsage(
                fetch_count=1,
                raw_details={"billable_successful_fetch": True},
            ),
            provider_request_id=response.headers.get("X-Request-Id"),
            raw_response=data,
        )
