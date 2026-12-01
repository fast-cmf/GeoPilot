"""Perplexity Agent API adapter using typed output items and explicit web search."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

import httpx

from app.modules.geo_monitoring.domain.entities import CostStatus
from app.modules.geo_monitoring.infrastructure.providers.contracts import (
    AnswerCitation,
    ProviderCapabilities,
    ProviderRequest,
    ProviderResult,
    ProviderUsage,
)
from app.modules.geo_monitoring.infrastructure.providers.errors import (
    ProviderError,
    ProviderProtocolError,
    raise_for_provider_response,
    raise_for_transport_error,
)
from app.modules.geo_monitoring.infrastructure.providers.normalization import (
    build_search_result,
)


@dataclass(frozen=True)
class PerplexityConfig:
    api_key: str = field(repr=False)
    base_url: str = "https://api.perplexity.ai"

    def __post_init__(self) -> None:
        if not self.api_key.strip():
            raise ValueError("Perplexity API key is required")
        if self.base_url.rstrip("/") != "https://api.perplexity.ai":
            raise ValueError("Perplexity endpoint must use the official HTTPS API")


class PerplexityAgentAdapter:
    provider_code = "perplexity_agent"

    def __init__(
        self,
        config: PerplexityConfig,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.config = config
        self._transport = transport

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            supports_answer=True,
            supports_search_results=True,
            supports_answer_citations=True,
            supports_citation_spans=True,
            supports_forced_search=False,
            supports_domain_filter=None,
            supports_locale=None,
            supports_reported_usage=True,
            supports_idempotency_key=None,
        )

    async def execute(
        self, request: ProviderRequest, *, timeout_seconds: float
    ) -> ProviderResult:
        if not request.prompt.strip() or not request.model_id:
            raise ValueError("Prompt and model_id are required")
        payload: dict[str, Any] = {
            "model": request.model_id,
            "input": request.prompt,
            "tools": [{"type": "web_search"}],
            "max_output_tokens": request.max_output_tokens,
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
                    f"{self.config.base_url.rstrip('/')}/v1/agent",
                    json=payload,
                    headers=headers,
                )
        except ProviderError:
            raise
        except httpx.TransportError as exc:
            raise_for_transport_error(exc)
        raise_for_provider_response(response)
        try:
            data = response.json()
        except ValueError as exc:
            raise ProviderProtocolError("PERPLEXITY_INVALID_JSON") from exc
        if not isinstance(data, dict) or not isinstance(data.get("output"), list):
            raise ProviderProtocolError("PERPLEXITY_INVALID_RESPONSE")
        if data.get("status") not in {None, "completed"}:
            raise ProviderProtocolError("PERPLEXITY_INCOMPLETE_RESPONSE")

        search_results = []
        search_queries: list[str] = []
        result_by_id: dict[str, Any] = {}
        answer_parts: list[str] = []
        for item in data["output"]:
            if not isinstance(item, dict):
                continue
            if item.get("type") == "search_results":
                queries = item.get("queries", [])
                if isinstance(queries, list):
                    search_queries.extend(
                        query for query in queries if isinstance(query, str)
                    )
                results = item.get("results", [])
                if not isinstance(results, list):
                    continue
                for result in results:
                    if not isinstance(result, dict) or not result.get("url"):
                        continue
                    normalized = build_search_result(
                        provider_code=self.provider_code,
                        url=str(result["url"]),
                        title=result.get("title"),
                        snippet=result.get("snippet"),
                        source_id=result.get("id"),
                        published_at=result.get("date"),
                        raw_metadata=result,
                    )
                    search_results.append(normalized)
                    if result.get("id") is not None:
                        result_by_id[str(result["id"])] = normalized
            elif item.get("type") == "message":
                message_content = item.get("content", [])
                if not isinstance(message_content, list):
                    continue
                for content in message_content:
                    if (
                        isinstance(content, dict)
                        and content.get("type") == "output_text"
                        and isinstance(content.get("text"), str)
                    ):
                        answer_parts.append(content["text"])

        answer_text = "".join(answer_parts)
        if not answer_text.strip():
            raise ProviderProtocolError("PERPLEXITY_EMPTY_ANSWER")
        citations: list[AnswerCitation] = []
        for match in re.finditer(r"\[web:(\d+)\]", answer_text):
            source = result_by_id.get(match.group(1))
            if source is not None:
                citations.append(
                    AnswerCitation(
                        source_key=source.source_key,
                        marker=match.group(0),
                        answer_start=match.start(),
                        answer_end=match.end(),
                        raw_metadata={"search_result_id": match.group(1)},
                    )
                )

        raw_usage = data.get("usage")
        if not isinstance(raw_usage, dict):
            raw_usage = {}
        raw_cost = raw_usage.get("cost")
        if isinstance(raw_cost, dict) and raw_cost.get("total_cost") is not None:
            try:
                parsed_cost = Decimal(str(raw_cost["total_cost"]))
            except (ArithmeticError, ValueError) as exc:
                raise ProviderProtocolError("PERPLEXITY_INVALID_COST") from exc
            if not parsed_cost.is_finite() or parsed_cost < 0:
                raise ProviderProtocolError("PERPLEXITY_INVALID_COST")
            cost_amount = parsed_cost
            currency = raw_cost.get("currency")
            cost_status = CostStatus.REPORTED if isinstance(currency, str) and currency else CostStatus.UNKNOWN
            if cost_status is CostStatus.UNKNOWN:
                cost_amount = None
        else:
            cost_amount = None
            currency = None
            cost_status = CostStatus.UNKNOWN
        tool_details = raw_usage.get("tool_calls_details", {})
        if not isinstance(tool_details, dict):
            tool_details = {}
        search_detail = tool_details.get("search_web", {})
        fetch_detail = tool_details.get("fetch_url", {})
        usage = ProviderUsage(
            input_tokens=self._optional_int(raw_usage.get("input_tokens")),
            output_tokens=self._optional_int(raw_usage.get("output_tokens")),
            total_tokens=self._optional_int(raw_usage.get("total_tokens")),
            search_count=self._invocation_count(search_detail),
            fetch_count=self._invocation_count(fetch_detail),
            cost_status=cost_status,
            cost_amount=cost_amount,
            currency=currency,
            raw_details=raw_usage,
        )
        return ProviderResult(
            provider_code=self.provider_code,
            retrieval_provider="perplexity",
            generation_provider=self._generation_provider(data.get("model")),
            model_id=data.get("model") or request.model_id,
            answer_text=answer_text or None,
            search_queries=tuple(dict.fromkeys(search_queries)),
            search_results=tuple(search_results),
            answer_citations=tuple(citations),
            usage=usage,
            provider_request_id=data.get("id"),
            raw_response=data,
            provider_metadata={"status": data.get("status")},
        )

    @staticmethod
    def _optional_int(value: Any) -> int | None:
        try:
            return int(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    @classmethod
    def _invocation_count(cls, value: Any) -> int | None:
        if isinstance(value, dict):
            return cls._optional_int(value.get("invocation"))
        return None

    @staticmethod
    def _generation_provider(model: Any) -> str | None:
        if not isinstance(model, str) or "/" not in model:
            return None
        return model.split("/", 1)[0]
