import json

import httpx
import pytest

from app.modules.geo_monitoring.infrastructure.providers.contracts import (
    ProviderRequest,
)
from app.modules.geo_monitoring.infrastructure.providers.deepseek_search import (
    DeepSeekConfig,
    DeepSeekFetchAdapter,
    DeepSeekSearchAdapter,
)
from app.modules.geo_monitoring.infrastructure.providers.errors import ProviderError
from app.modules.geo_monitoring.infrastructure.providers.normalization import (
    build_search_result,
    normalize_public_url,
    validate_provider_fetch_url,
)
from app.modules.geo_monitoring.infrastructure.providers.perplexity_agent import (
    PerplexityAgentAdapter,
    PerplexityConfig,
)
from app.modules.geo_monitoring.infrastructure.providers.qwen_dashscope import (
    DashScopeConfig,
    QwenDashScopeAdapter,
)


@pytest.mark.anyio
async def test_qwen_dashscope_parses_sse_search_sources_citations_and_usage() -> None:
    captured: dict[str, object] = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["headers"] = dict(request.headers)
        captured["body"] = json.loads(request.content)
        events = [
            {
                "request_id": "dashscope-request-1",
                "model": "qwen4-plus",
                "output": {
                    "search_info": {
                        "search_results": [
                            {
                                "index": 1,
                                "url": "https://EXAMPLE.com/article#section",
                                "title": "Example source",
                                "site_name": "Example",
                            }
                        ]
                    },
                    "choices": [
                        {"message": {"content": [{"text": "答案来自来源"}]}}
                    ],
                },
                "usage": {},
            },
            {
                "request_id": "dashscope-request-1",
                "output": {
                    "choices": [
                        {"message": {"content": [{"text": "[ref_1]"}]}}
                    ]
                },
                "usage": {
                    "input_tokens": 20,
                    "output_tokens": 8,
                    "total_tokens": 28,
                    "plugins": {"search": {"count": 2, "strategy": "max"}},
                },
            },
        ]
        body = "".join(
            f"event: result\ndata: {json.dumps(event)}\n\n"
            for event in events
        )
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            text=body,
        )

    adapter = QwenDashScopeAdapter(
        DashScopeConfig(
            api_key="test-dashscope-secret",
            workspace_id="test-workspace",
            region="cn-beijing",
        ),
        transport=httpx.MockTransport(handler),
    )
    result = await adapter.execute(
        ProviderRequest(
            prompt="请搜索品牌资料",
            model_id="qwen4-plus",
            search_mode="max",
            max_output_tokens=1200,
        ),
        timeout_seconds=5,
    )

    assert captured["url"] == (
        "https://test-workspace.cn-beijing.maas.aliyuncs.com/"
        "api/v1/services/aigc/multimodal-generation/generation"
    )
    headers = captured["headers"]
    assert isinstance(headers, dict)
    assert headers["authorization"] == "Bearer test-dashscope-secret"
    body = captured["body"]
    assert isinstance(body, dict)
    assert body["parameters"]["enable_search"] is True
    assert body["parameters"]["search_options"]["forced_search"] is True
    assert body["parameters"]["search_options"]["enable_citation"] is True
    assert result.answer_text == "答案来自来源[ref_1]"
    assert result.generation_provider == "qwen"
    assert result.model_id == "qwen4-plus"
    assert len(result.search_results) == 1
    assert result.search_results[0].url == "https://example.com/article"
    assert len(result.answer_citations) == 1
    assert result.answer_citations[0].answer_start == 6
    assert result.usage.input_tokens == 20
    assert result.usage.search_count == 2
    assert result.provider_request_id == "dashscope-request-1"
    assert "test-dashscope-secret" not in json.dumps(result.raw_response)


@pytest.mark.anyio
async def test_qwen_agent_strategy_does_not_send_unsupported_citation_options() -> None:
    captured: dict[str, object] = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            text=(
                'data: {"request_id":"agent-1","output":{"choices":[{"message":{"content":"ok"}}],'
                '"search_info":{"search_results":[]}},"usage":{}}\n\n'
            ),
        )

    adapter = QwenDashScopeAdapter(
        DashScopeConfig("test-key", "workspace"),
        transport=httpx.MockTransport(handler),
    )
    await adapter.execute(
        ProviderRequest(prompt="test", model_id="qwen4-plus", search_mode="agent"),
        timeout_seconds=5,
    )
    body = captured["body"]
    assert isinstance(body, dict)
    options = body["parameters"]["search_options"]
    assert options == {"search_strategy": "agent", "enable_source": True}


@pytest.mark.anyio
async def test_perplexity_agent_separates_search_results_and_answer_citations() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://api.perplexity.ai/v1/agent"
        assert request.headers["authorization"] == "Bearer test-perplexity-secret"
        payload = json.loads(request.content)
        assert payload["tools"] == [{"type": "web_search"}]
        return httpx.Response(
            200,
            json={
                "id": "resp_123",
                "status": "completed",
                "model": "openai/gpt-5.6",
                "output": [
                    {
                        "type": "search_results",
                        "queries": ["brand official site"],
                        "results": [
                            {
                                "id": 1,
                                "title": "Official source",
                                "url": "https://example.com/",
                                "snippet": "Provider search result",
                                "date": "2026-11-30",
                            }
                        ],
                    },
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": "该品牌来自官网。[web:1]",
                                "annotations": [],
                            }
                        ],
                    },
                ],
                "usage": {
                    "input_tokens": 100,
                    "output_tokens": 30,
                    "total_tokens": 130,
                    "cost": {"total_cost": 0.0125, "currency": "USD"},
                    "tool_calls_details": {
                        "search_web": {"invocation": 1}
                    },
                },
            },
        )

    adapter = PerplexityAgentAdapter(
        PerplexityConfig("test-perplexity-secret"),
        transport=httpx.MockTransport(handler),
    )
    result = await adapter.execute(
        ProviderRequest(
            prompt="品牌官网是什么？",
            model_id="openai/gpt-5.6",
            max_output_tokens=500,
        ),
        timeout_seconds=5,
    )
    assert result.answer_text == "该品牌来自官网。[web:1]"
    assert result.generation_provider == "openai"
    assert result.search_queries == ("brand official site",)
    assert len(result.search_results) == 1
    assert len(result.answer_citations) == 1
    assert result.answer_citations[0].source_key == result.search_results[0].source_key
    assert result.usage.search_count == 1
    assert str(result.usage.cost_amount) == "0.0125"
    assert result.usage.currency == "USD"
    assert result.provider_request_id == "resp_123"


@pytest.mark.anyio
async def test_perplexity_does_not_invent_citations_when_search_metadata_is_missing() -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": "resp_no_sources",
                "status": "completed",
                "model": "perplexity/sonar",
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": "答案中虽然写了 [web:1]，但没有来源元数据。",
                            }
                        ],
                    }
                ],
                "usage": {},
            },
        )

    adapter = PerplexityAgentAdapter(
        PerplexityConfig("test-key"),
        transport=httpx.MockTransport(handler),
    )
    result = await adapter.execute(
        ProviderRequest(prompt="question", model_id="perplexity/sonar"),
        timeout_seconds=5,
    )
    assert result.search_results == ()
    assert result.answer_citations == ()
    assert result.usage.search_count is None


@pytest.mark.anyio
async def test_deepseek_search_is_search_evidence_not_an_ai_answer() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://api.deepseek.com/v1/tools/search"
        assert request.headers["authorization"] == "Bearer test-deepseek-secret"
        assert json.loads(request.content) == {
            "query": "GeoPilot GEO monitoring",
            "count": 5,
            "need_content": True,
            "ori_question": "GeoPilot GEO monitoring",
        }
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "GEO monitoring",
                        "url": "https://example.com/geo",
                        "snippet": "Search snippet",
                        "summary": "Long search summary",
                        "rerank_score": 2.4,
                        "authority": 3,
                    }
                ]
            },
        )

    adapter = DeepSeekSearchAdapter(
        DeepSeekConfig("test-deepseek-secret"),
        transport=httpx.MockTransport(handler),
    )
    result = await adapter.search(
        ProviderRequest(
            prompt="GeoPilot GEO monitoring",
            max_search_results=5,
            need_content=True,
        ),
        timeout_seconds=5,
    )
    assert result.answer_text is None
    assert result.generation_provider is None
    assert result.answer_citations == ()
    assert len(result.search_results) == 1
    assert result.search_results[0].snippet == "Search snippet"
    assert result.usage.search_count == 1
    assert result.usage.raw_details["billable_successful_search"] is True


@pytest.mark.anyio
async def test_deepseek_empty_search_is_valid_and_not_billable() -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": []})

    adapter = DeepSeekSearchAdapter(
        DeepSeekConfig("test-key"),
        transport=httpx.MockTransport(handler),
    )
    result = await adapter.search(
        ProviderRequest(prompt="no results"),
        timeout_seconds=5,
    )
    assert result.search_results == ()
    assert result.usage.search_count == 1
    assert result.usage.raw_details["billable_successful_search"] is False


@pytest.mark.anyio
async def test_deepseek_fetch_only_accepts_public_search_result_urls() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://api.deepseek.com/v1/tools/fetch"
        assert json.loads(request.content) == {"url": "https://example.com/article"}
        return httpx.Response(
            200,
            json={"title": "Fetched article", "content": "# Article\nVerified page"},
        )

    adapter = DeepSeekFetchAdapter(
        DeepSeekConfig("test-key"),
        transport=httpx.MockTransport(handler),
    )
    search_result = build_search_result(
        provider_code="deepseek_search",
        url="https://example.com/article",
        title="Search title",
    )
    result = await adapter.fetch(search_result, timeout_seconds=5)
    assert result.answer_text is None
    assert result.search_results == ()
    assert result.fetched_pages[0].title == "Fetched article"
    assert result.fetched_pages[0].source_key == search_result.source_key
    assert result.usage.fetch_count == 1

    unsafe = build_search_result(
        provider_code="deepseek_search",
        url="https://127.0.0.1/admin",
    )
    with pytest.raises(ValueError, match="public"):
        await adapter.fetch(unsafe, timeout_seconds=5)

    unrelated = build_search_result(
        provider_code="perplexity_agent",
        url="https://example.com/article",
    )
    with pytest.raises(ValueError, match="DeepSeek Search"):
        await adapter.fetch(unrelated, timeout_seconds=5)


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "https://user:pass@example.com/",
        "http://localhost/admin",
        "http://10.0.0.1/internal",
        "http://0x7f.0.0.1/internal",
        "https://example.com.local/private",
    ],
)
def test_provider_url_normalization_rejects_unsafe_targets(url: str) -> None:
    with pytest.raises(ValueError):
        validate_provider_fetch_url(url)


def test_url_normalization_is_stable_and_removes_fragments() -> None:
    assert normalize_public_url("HTTPS://Example.COM:443/path#section") == (
        "https://example.com/path"
    )


@pytest.mark.anyio
async def test_generation_provider_429_is_retryable_without_unknown_outcome() -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429,
            headers={"Retry-After": "7"},
            json={"error": {"message": "rate limited"}},
        )

    adapter = PerplexityAgentAdapter(
        PerplexityConfig("test-secret"),
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ProviderError) as captured:
        await adapter.execute(
            ProviderRequest(prompt="test", model_id="openai/gpt-5.6"),
            timeout_seconds=5,
        )
    assert captured.value.retryable is True
    assert captured.value.outcome_unknown is False
    assert captured.value.retry_after_seconds == 7
    assert "test-secret" not in str(captured.value)


@pytest.mark.anyio
async def test_generation_provider_server_error_is_marked_ambiguous() -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "unavailable"})

    adapter = QwenDashScopeAdapter(
        DashScopeConfig("test-secret", "workspace"),
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ProviderError) as captured:
        await adapter.execute(
            ProviderRequest(prompt="test", model_id="qwen4-plus"),
            timeout_seconds=5,
        )
    assert captured.value.retryable is True
    assert captured.value.outcome_unknown is True


@pytest.mark.anyio
async def test_read_only_deepseek_search_timeout_is_safe_to_retry() -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("provider timed out")

    adapter = DeepSeekSearchAdapter(
        DeepSeekConfig("test-secret"),
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ProviderError) as captured:
        await adapter.search(
            ProviderRequest(prompt="test"),
            timeout_seconds=5,
        )
    assert captured.value.retryable is True
    assert captured.value.outcome_unknown is False


@pytest.mark.anyio
async def test_invalid_provider_json_is_classified_without_raw_body() -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not-json")

    adapter = PerplexityAgentAdapter(
        PerplexityConfig("test-secret"),
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ProviderError) as captured:
        await adapter.execute(
            ProviderRequest(prompt="test", model_id="openai/gpt-5.6"),
            timeout_seconds=5,
        )
    assert captured.value.code == "PERPLEXITY_INVALID_JSON"
    assert "test-secret" not in str(captured.value)


def test_provider_request_contract_rejects_unsafe_limits() -> None:
    with pytest.raises(ValueError, match="Maximum search results"):
        ProviderRequest(prompt="query", max_search_results=51)
    with pytest.raises(ValueError, match="Maximum output tokens"):
        ProviderRequest(prompt="query", max_output_tokens=0)
    with pytest.raises(ValueError, match="required"):
        ProviderRequest(prompt="   ")


def test_url_normalization_supports_ipv6_and_blocks_non_public_fetch_targets() -> None:
    assert normalize_public_url("https://[2001:4860:4860::8888]/") == (
        "https://[2001:4860:4860::8888]/"
    )
    with pytest.raises(ValueError, match="public"):
        validate_provider_fetch_url("https://[::1]/admin")


@pytest.mark.anyio
async def test_unknown_model_response_is_not_retried() -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"code": "model_not_found"})

    adapter = QwenDashScopeAdapter(
        DashScopeConfig("test-secret", "workspace"),
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ProviderError) as captured:
        await adapter.execute(
            ProviderRequest(prompt="test", model_id="unknown-model"),
            timeout_seconds=5,
        )
    assert captured.value.status_code == 400
    assert captured.value.retryable is False
    assert captured.value.outcome_unknown is False


def test_provider_configs_never_expose_api_keys_in_repr() -> None:
    assert "test-qwen-secret" not in repr(
        DashScopeConfig("test-qwen-secret", "workspace")
    )
    assert "test-perplexity-secret" not in repr(
        PerplexityConfig("test-perplexity-secret")
    )
    assert "test-deepseek-secret" not in repr(
        DeepSeekConfig("test-deepseek-secret")
    )


@pytest.mark.anyio
async def test_generation_provider_connect_timeout_is_safe_to_retry() -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("connection timed out")

    adapter = PerplexityAgentAdapter(
        PerplexityConfig("test-secret"),
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ProviderError) as captured:
        await adapter.execute(
            ProviderRequest(prompt="test", model_id="openai/gpt-5.6"),
            timeout_seconds=5,
        )
    assert captured.value.retryable is True
    assert captured.value.outcome_unknown is False


@pytest.mark.anyio
async def test_generation_provider_read_timeout_is_unknown_and_not_retried() -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("response timed out")

    adapter = PerplexityAgentAdapter(
        PerplexityConfig("test-secret"),
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ProviderError) as captured:
        await adapter.execute(
            ProviderRequest(prompt="test", model_id="openai/gpt-5.6"),
            timeout_seconds=5,
        )
    assert captured.value.retryable is False
    assert captured.value.outcome_unknown is True


def test_deepseek_fetch_url_length_is_bounded() -> None:
    with pytest.raises(ValueError, match="length"):
        validate_provider_fetch_url("https://example.com/" + "a" * 8200)


@pytest.mark.anyio
async def test_qwen_turbo_applies_normalized_site_filters() -> None:
    captured: dict[str, object] = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            text=(
                'data: {"output":{"choices":[{"message":{"content":"ok"}}]},'
                '"usage":{}}\n\n'
            ),
        )

    adapter = QwenDashScopeAdapter(
        DashScopeConfig("test-key", "workspace"),
        transport=httpx.MockTransport(handler),
    )
    await adapter.execute(
        ProviderRequest(
            prompt="test",
            model_id="qwen4-plus",
            search_mode="turbo",
            allowed_domains=("Example.com.", "新闻.example"),
        ),
        timeout_seconds=5,
    )
    body = captured["body"]
    assert isinstance(body, dict)
    assert body["parameters"]["search_options"]["assigned_site_list"] == [
        "example.com",
        "xn--efvy88h.example",
    ]


@pytest.mark.anyio
async def test_qwen_rejects_site_filters_on_unsupported_search_strategy() -> None:
    adapter = QwenDashScopeAdapter(DashScopeConfig("test-key", "workspace"))
    with pytest.raises(ValueError, match="turbo"):
        await adapter.execute(
            ProviderRequest(
                prompt="test",
                model_id="qwen4-plus",
                search_mode="max",
                allowed_domains=("example.com",),
            ),
            timeout_seconds=5,
        )


@pytest.mark.anyio
async def test_deepseek_search_applies_domain_and_locale_filters() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        assert payload == {
            "query": (
                "GeoPilot GEO monitoring site:example.com OR "
                "site:news.example lang:zh"
            ),
            "count": 10,
            "need_content": False,
            "ori_question": "GeoPilot GEO monitoring",
        }
        return httpx.Response(200, json={"results": []})

    adapter = DeepSeekSearchAdapter(
        DeepSeekConfig("test-key"),
        transport=httpx.MockTransport(handler),
    )
    result = await adapter.search(
        ProviderRequest(
            prompt="GeoPilot GEO monitoring",
            locale="zh-CN",
            allowed_domains=("Example.com", "news.example"),
        ),
        timeout_seconds=5,
    )
    assert result.search_queries == (
        "GeoPilot GEO monitoring site:example.com OR site:news.example lang:zh",
    )


def test_allowed_domain_normalization_rejects_urls_and_ip_addresses() -> None:
    from app.modules.geo_monitoring.infrastructure.providers.normalization import (
        normalize_domain,
    )

    assert normalize_domain("新闻.example") == "xn--efvy88h.example"
    for value in ("https://example.com", "example.com:443", "127.0.0.1", "0x7f.0.0.1"):
        with pytest.raises(ValueError):
            normalize_domain(value)
