"""Qwen DashScope native grounded-search adapter (SSE, no SDK dependency)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.modules.geo_monitoring.domain.entities import CostStatus
from app.modules.geo_monitoring.infrastructure.providers.contracts import (
    AnswerCitation,
    ProviderCapabilities,
    ProviderRequest,
    ProviderResult,
    ProviderUsage,
    SearchResult,
)
from app.modules.geo_monitoring.infrastructure.providers.errors import (
    ProviderError,
    ProviderProtocolError,
    raise_for_provider_response,
    raise_for_transport_error,
)
from app.modules.geo_monitoring.infrastructure.providers.normalization import (
    build_search_result,
    normalize_domain,
)


@dataclass(frozen=True)
class DashScopeConfig:
    api_key: str = field(repr=False)
    workspace_id: str
    region: str = "cn-beijing"

    def __post_init__(self) -> None:
        if not self.api_key.strip():
            raise ValueError("DashScope API key is required")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", self.workspace_id):
            raise ValueError("Invalid DashScope workspace identifier")
        if not re.fullmatch(r"[a-z0-9-]{2,32}", self.region):
            raise ValueError("Invalid DashScope region")

    @property
    def endpoint(self) -> str:
        return (
            f"https://{self.workspace_id}.{self.region}.maas.aliyuncs.com"
            "/api/v1/services/aigc/multimodal-generation/generation"
        )


class QwenDashScopeAdapter:
    provider_code = "qwen_dashscope"

    def __init__(
        self,
        config: DashScopeConfig,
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
            supports_forced_search=True,
            supports_domain_filter=True,
            supports_locale=False,
            supports_reported_usage=True,
            supports_idempotency_key=None,
        )

    async def execute(
        self, request: ProviderRequest, *, timeout_seconds: float
    ) -> ProviderResult:
        if not request.prompt.strip() or not request.model_id:
            raise ValueError("Prompt and model_id are required")
        strategy = request.search_mode or "turbo"
        if strategy not in {"turbo", "max", "agent", "agent_max"}:
            raise ValueError("Unsupported DashScope search strategy")

        search_options: dict[str, Any] = {
            "search_strategy": strategy,
            "enable_source": True,
        }
        if request.allowed_domains and strategy != "turbo":
            raise ValueError("DashScope domain filters are supported only with turbo search")
        if request.allowed_domains:
            search_options["assigned_site_list"] = list(
                dict.fromkeys(
                    normalize_domain(domain) for domain in request.allowed_domains
                )
            )
        if strategy in {"turbo", "max"}:
            search_options.update(
                {
                    "forced_search": request.force_search,
                    "enable_citation": True,
                    "citation_format": "[ref_<number>]",
                    "prepend_search_result": True,
                }
            )
        payload = {
            "model": request.model_id,
            "input": {
                "messages": [
                    {
                        "role": "user",
                        "content": [{"text": request.prompt}],
                    }
                ]
            },
            "parameters": {
                "incremental_output": True,
                "max_tokens": request.max_output_tokens,
                "enable_search": True,
                "search_options": search_options,
            },
        }
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
            "X-DashScope-SSE": "enable",
        }
        events: list[dict[str, Any]] = []
        try:
            async with httpx.AsyncClient(
                timeout=timeout_seconds, transport=self._transport
            ) as client:
                async with client.stream(
                    "POST", self.config.endpoint, json=payload, headers=headers
                ) as response:
                    raise_for_provider_response(response)
                    if "application/json" in response.headers.get("content-type", ""):
                        parsed = response.json()
                        if not isinstance(parsed, dict):
                            raise ProviderProtocolError()
                        events.append(parsed)
                    else:
                        pending_data: list[str] = []
                        async for line in response.aiter_lines():
                            if not line:
                                self._flush_sse_data(pending_data, events)
                                continue
                            if line.startswith("data:"):
                                pending_data.append(line[5:].strip())
                        self._flush_sse_data(pending_data, events)
        except ProviderError:
            raise
        except httpx.TransportError as exc:
            raise_for_transport_error(exc)

        if not events:
            raise ProviderProtocolError("DASHSCOPE_EMPTY_STREAM")

        answer_parts: list[str] = []
        source_by_index: dict[str, SearchResult] = {}
        raw_usage: dict[str, Any] = {}
        request_id: str | None = None
        actual_model = request.model_id
        for event in events:
            request_id = event.get("request_id") or request_id
            actual_model = event.get("model") or actual_model
            output = event.get("output")
            if not isinstance(output, dict):
                continue
            search_info = output.get("search_info")
            if isinstance(search_info, dict):
                search_items = search_info.get("search_results", [])
                if not isinstance(search_items, list):
                    search_items = []
                for item in search_items:
                    if not isinstance(item, dict) or not item.get("url"):
                        continue
                    result = build_search_result(
                        provider_code=self.provider_code,
                        url=str(item["url"]),
                        title=item.get("title"),
                        snippet=item.get("snippet") or item.get("summary"),
                        source_id=item.get("index"),
                        rank_score=item.get("rerank_score"),
                        raw_metadata=item,
                    )
                    source_by_index[str(item.get("index", result.source_id))] = result
            choices = output.get("choices", [])
            if not isinstance(choices, list):
                choices = []
            for choice in choices:
                if not isinstance(choice, dict):
                    continue
                message = choice.get("message")
                if isinstance(message, dict):
                    answer_parts.append(self._content_text(message.get("content")))
                delta = choice.get("delta")
                if isinstance(delta, dict):
                    answer_parts.append(self._content_text(delta.get("content")))
            usage = event.get("usage")
            if isinstance(usage, dict) and usage:
                raw_usage = usage

        answer_text = "".join(answer_parts)
        if not answer_text.strip():
            raise ProviderProtocolError("DASHSCOPE_EMPTY_ANSWER")
        citations: list[AnswerCitation] = []
        for match in re.finditer(r"\[ref_(\d+)\]", answer_text):
            source = source_by_index.get(match.group(1))
            if source is not None:
                citations.append(
                    AnswerCitation(
                        source_key=source.source_key,
                        marker=match.group(0),
                        answer_start=match.start(),
                        answer_end=match.end(),
                        raw_metadata={"source_index": match.group(1)},
                    )
                )
        plugins = raw_usage.get("plugins", {})
        search_usage = plugins.get("search", {}) if isinstance(plugins, dict) else {}
        if not isinstance(search_usage, dict):
            search_usage = {}
        usage = ProviderUsage(
            input_tokens=self._optional_int(raw_usage.get("input_tokens")),
            output_tokens=self._optional_int(raw_usage.get("output_tokens")),
            total_tokens=self._optional_int(raw_usage.get("total_tokens")),
            search_count=self._optional_int(search_usage.get("count")),
            cost_status=CostStatus.UNKNOWN,
            raw_details=raw_usage,
        )
        return ProviderResult(
            provider_code=self.provider_code,
            retrieval_provider="alibaba_dashscope",
            generation_provider="qwen",
            model_id=actual_model,
            answer_text=answer_text or None,
            search_queries=(),
            search_results=tuple(source_by_index.values()),
            answer_citations=tuple(citations),
            usage=usage,
            provider_request_id=request_id,
            raw_response={"events": events},
            provider_metadata={"search_strategy": strategy},
        )

    @staticmethod
    def _flush_sse_data(
        pending_data: list[str], events: list[dict[str, Any]]
    ) -> None:
        if not pending_data:
            return
        raw = "\n".join(pending_data)
        pending_data.clear()
        if raw == "[DONE]":
            return
        try:
            event = json.loads(raw)
        except ValueError as exc:
            raise ProviderProtocolError("DASHSCOPE_INVALID_SSE_JSON") from exc
        if isinstance(event, dict):
            events.append(event)

    @staticmethod
    def _content_text(value: Any) -> str:
        if isinstance(value, str):
            return value
        if isinstance(value, list):
            return "".join(
                str(item["text"])
                for item in value
                if isinstance(item, dict) and isinstance(item.get("text"), str)
            )
        return ""

    @staticmethod
    def _optional_int(value: Any) -> int | None:
        try:
            return int(value) if value is not None else None
        except (TypeError, ValueError):
            return None
