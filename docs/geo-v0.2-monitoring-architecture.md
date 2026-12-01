# GeoPilot V0.2：GEO 监测采集架构

- 日期：2026-11-30
- 状态：Phase 1–3 已实现（PR #2–#4）；PR #4 五项 CI 工作流全部通过；Async Worker、预算与真实 API smoke 待实现/授权
- 关联：[V0.2 供应商矩阵](./geo-v0.2-provider-matrix.md)、[V0.2 实施任务](./geo-v0.2-implementation-plan.md)、[ADR-0015](./adr/0015-geo-provider-sampling-boundary.md)
- 架构约束：[仓库开发规范](../AGENTS.md)、[模块开发指南](./module-guide.md)

## 1. 目标与非目标

### 目标

- 在同一套任务和证据模型中，安全采集不同 AI / 搜索供应商的结果。
- 明确区分模型生成方、搜索/检索方和被测消费端。
- 保存原始回答、搜索结果、模型明确引用、调用元数据、费用和错误。
- 支持可重试、可追踪、租户隔离、预算限制的异步执行。
- 先以 mock provider 验证契约，再在用户批准后做最小真实 API smoke test。

### V0.2 非目标

- 不实现完整品牌资产、竞品管理、问题自动生成、GEO 看板、优化工单或报告系统（这些属于 V0.3/V0.4）。
- 不宣称 API 结果等同 ChatGPT、Gemini、Perplexity 等消费端产品结果。
- 不做浏览器自动登录、验证码绕过、反爬绕过或非授权消费端采样。
- 不自动发布网站内容，不承诺 AI 推荐排名。
- 不在没有用户批准的情况下发起真实付费 API 请求。

## 2. 模块边界

新增业务模块建议命名：

| 属性 | 取值 |
| --- | --- |
| Module code | `geo_monitoring` |
| Edition | `geo` |
| PostgreSQL schema | `geo` |
| Alembic namespace | `geo_monitoring` |
| API prefix | `/api/v1/geo` |
| Permission prefix | `geo.monitoring` |
| Dependency | `platform` |

目录目标：

```text
backend/app/modules/geo_monitoring/
  module.py
  public_api/
    dto.py
  domain/
    entities.py
    policies.py
  application/
    ports.py
    services/
      create_run.py
      execute_sample.py
      record_result.py
  infrastructure/
    models.py
    repository.py
    run_repository.py
    providers/
      contracts.py
      errors.py
      normalization.py
      qwen_dashscope.py
      perplexity_agent.py
      deepseek_search.py
    pricing.py
  routes/
    monitor_runs.py
  migrations/
```

`module.py` 通过现有 `ModuleDefinition` 声明依赖、Router、权限、迁移、事件和 worker 标识；不得修改中央 Router 或把 GEO 业务模型放入 `app.models`。

首期前端可以先不加业务页面；API contract 与 mock PoC 通过后，再在 `frontend/apps/web-antd/src/modules/geo_monitoring/` 增加页面与生成客户端。

## 3. 采集通道与字段分离

每条样本至少保存：

| 字段 | 示例 | 说明 |
| --- | --- | --- |
| `surface_kind` | `model_grounded_api` | 数据面类型 |
| `surface_id` | `qwen_dashscope_grounded` | 实际被测 API / 消费端表面 |
| `retrieval_provider` | `alibaba_dashscope` | 检索服务提供方 |
| `generation_provider` | `qwen` | 生成模型提供方；搜索 API-only 时为空 |
| `model_id` | `qwen-plus` | 实际模型 ID / 快照 |
| `model_version` | provider response value | 供应商返回时保存；否则 null |
| `protocol` | `dashscope` / `responses` / `agent_api` | 请求协议 |
| `search_mode` | `turbo` / `agent` / `required` | 实际搜索策略 |
| `region` | `cn-beijing` / `global` | 请求区域；未知时为空 |
| `locale` | `zh-CN` | 提示语言/地区 |
| `sampling_method` | `api_grounded` | 实际采样方法 |
| `prompt_version_id` | UUID | 固定问题版本 |
| `sample_index` | 1 | 同口径重复采样编号 |

不能只保存一个 `engine` 字段，因为 Perplexity Agent API 可以选择其他模型家族，Qwen/DeepSeek 的搜索结果也可能由独立搜索服务生成。

## 4. Provider Adapter 契约

**实施状态（2026-12-01）：** Provider-neutral dataclasses / Protocol、稳定错误分类、URL / evidence key 规范化，以及 Qwen DashScope、Perplexity Agent、DeepSeek Search / Fetch 的 HTTP adapters 已落地在 `backend/app/modules/geo_monitoring/infrastructure/providers/`。CI fixtures 使用 `httpx.MockTransport`，不会连接真实供应商，也不会产生供应商费用。模型生成 API 的 408 / 5xx / timeout 标记为 outcome unknown；429 按 Retry-After 安全退避；DeepSeek Search / Fetch 为只读 API，按供应商文档可安全重试。真实 API smoke 仍需单独批准。



Provider Adapter 负责协议差异，不负责租户、计费产品策略、指标汇总或品牌匹配。

建议核心接口：

```python
class ProviderAdapter(Protocol):
    provider_code: str

    def capabilities(self) -> ProviderCapabilities: ...

    async def execute(
        self,
        request: ProviderRequest,
        *,
        timeout_seconds: float,
    ) -> ProviderResult: ...
```

### ProviderCapabilities

至少描述：

- `supports_answer`
- `supports_search_results`
- `supports_answer_citations`
- `supports_citation_spans`
- `supports_forced_search`
- `supports_domain_filter`
- `supports_locale`
- `supports_reported_usage`
- `supports_idempotency_key`

能力必须是明确的 true/false/unknown，不能以一个泛化的 OpenAI-compatible 标记推断全部功能。

### ProviderRequest

- 固定的 prompt 文本及版本。
- `surface_kind`、`surface_id`、`retrieval_provider`、`generation_provider`、`model_id`。
- 语言、地区、搜索策略、域名过滤、最大搜索次数。
- 采样 ID、内部幂等键、预算上限和超时。
- 不包含数据库 Session、租户 ORM 对象或 API key。

### ProviderResult

```text
answer_text: string | null
search_queries: SearchQuery[]
search_results: SearchResult[]
answer_citations: AnswerCitation[]
usage: ProviderUsage
provider_request_id: string | null
raw_response: JSON
provider_metadata: JSON
```

SearchResult 与 AnswerCitation 必须分开保存：

- SearchResult：搜索服务返回的网页结果；不能自动视为模型引用。
- AnswerCitation：供应商明确将回答片段映射到来源的引用证据。
- TextExtractedUrl：仅从回答正文中解析出的 URL，必须标记 `unverified`，不能计入官网引用率。
- ManualObservation：未来授权人工消费端采样的记录。

禁止根据回答文字补造来源 URL、标题、引用位置或搜索查询。

## 5. 数据模型建议

V0.2 建议控制在五类核心表：

| 表 | 所有者 | 关键字段 |
| --- | --- | --- |
| `geo.prompt` | tenant | id、tenant_id、text、locale、version、is_active |
| `geo.monitor_run` | tenant | id、tenant_id、status、prompt_version、surface_id、sampling_method、requested_samples、idempotency_key、created_by |
| `geo.monitor_sample` | tenant | id、tenant_id、run_id、sample_index、provider/model/surface、status、answer_text、started_at、finished_at |
| `geo.provider_attempt` | tenant | id、tenant_id、sample_id、attempt_no、provider_request_id、http_status、error_code、duration_ms、usage、cost |
| `geo.evidence` | tenant | id、tenant_id、sample_id、evidence_kind、url、normalized_url、domain、title、snippet、answer_start/end、position、raw_metadata |

所有租户表必须：

- 有不可变 `tenant_id`。
- 通过独立模块迁移建立主键、唯一约束、索引和外键。
- 开启并 FORCE RLS；`app_runtime` 未设置可信 tenant scope 时不得读写。
- Repository 的查询仍显式包含 tenant 条件；RLS 是第二道边界，不替代应用层检查。
- 跨租户负向测试在真实 `app_runtime` 角色下运行。

**前置架构任务：** 当前 Platform tenant UoW 的 ORM 自动过滤模型集合由 Platform 内部静态声明，不能让 Platform 反向导入 GEO ORM。采用以下注册机制：

- 在共享 `app.modules.contracts` 定义不依赖 SQLModel 的 `TenantOwned` marker。
- `ModuleDefinition` 增加 `tenant_owned_models: tuple[type[TenantOwned], ...]`；GEO 的每个 tenant-owned ORM model 必须继承 marker，并有真实 `tenant_id` 列。
- 组合根只收集当前 Edition 已启用模块的声明模型，并将模型类型注册给 Platform Tenant UoW；模型类型不序列化进 Build Manifest，Manifest 仍只保存模块版本、迁移和 OpenAPI 摘要。
- Platform Tenant UoW 对 Platform 静态模型和组合根注册的业务模型统一执行 ORM 自动过滤、flush 归属校验；所有模块表仍必须有 ENABLE/FORCE RLS policy。
- `platform.web_api` 暴露稳定的 TenantUnitOfWork context-manager 工厂。API 使用可信 CurrentTenant 激活请求 scope；Worker、Schedule 和 CLI 使用同一公开工厂进入逐租户 UoW。

该方案由组合根把模型类型传入 Platform，不允许 Platform import `geo_monitoring.models`，也不允许 GEO 模块 import `app.platform.tenant_uow` 等内部实现。

API key 在 V0.2 初始 smoke 阶段由平台运维通过环境变量注入，禁止存进普通配置表或返回给前端。若进入客户自带 Key / per-tenant Key 阶段，必须通过 Platform 的 `SensitiveValueProtector` 公开契约加密保存，API 只返回掩码与指纹，不返回明文。

## 6. 任务与 Worker 执行模型

### Run / Sample 状态

```text
MonitorRun:
  queued -> running -> succeeded
                   -> partial
                   -> failed
                   -> cancelled

MonitorSample:
  queued -> leased -> running -> succeeded
                             -> retry_wait
                             -> failed
                             -> unknown_outcome
```

### 长耗时请求边界

1. API 在短事务内创建 Run / Sample 并提交。
2. Worker 在短事务内使用 `FOR UPDATE SKIP LOCKED` 领取一个 Sample，写入 `lease_owner`、`lease_expires_at`、`attempt_no`，然后提交。
3. Worker 在数据库事务外调用 Provider Adapter。
4. Worker 在新的 Tenant UoW 中保存回答、来源、usage、cost 和状态。
5. 任务租约过期后允许重新领取；所有写入都以 Sample ID + attempt ID 幂等。
6. 汇总 Run 状态必须使用条件更新或唯一汇总记录，避免重复计数。

不能把网络请求放在持有数据库锁的事务里。不能把现有 Outbox Event 当作一个可长时间占用的网络请求事务。

### 重试和重复计费

- 408、429、5xx 和明确可重试的连接错误可按退避策略重试；遵循 Retry-After。
- 认证失败、无效参数、权限错误等 4xx 默认不重试。
- 若请求超时但供应商可能已接收并计费，且没有供应商幂等保证，则状态为 `unknown_outcome`；默认不自动再次发送。
- 保存每次 attempt，不覆盖历史错误或供应商 request ID。
- 只有可确认的供应商账单/usage 才标记 `reported`；估算标记 `estimated`；无法确认标记 `unknown`。

### 预算熔断

每次调用前检查：

- 租户日/月预算。
- Run 预算。
- Provider 单次最大 token / 最大搜索次数。
- 当前模型与搜索策略的价格版本。
- 预算未知时默认拒绝批量运行，仅允许受控单条 smoke test。

不在 V0.2 实现客户自动扣费；只记录供应商成本与租户用量。

## 7. HTTP API 草案

| Method | Path | 说明 |
| --- | --- | --- |
| POST | `/api/v1/geo/prompts` | 新建 / 导入一条手动 Prompt |
| GET | `/api/v1/geo/prompts` | 当前租户 Prompt 列表 |
| POST | `/api/v1/geo/monitor-runs` | 创建一次受预算约束的监测批次 |
| GET | `/api/v1/geo/monitor-runs` | 查询批次列表 |
| GET | `/api/v1/geo/monitor-runs/{run_id}` | 查询批次状态、样本与证据 |
| POST | `/api/v1/geo/monitor-runs/{run_id}/cancel` | 取消尚未执行的样本 |

权限码建议：

- `geo.monitoring:prompt:read`
- `geo.monitoring:prompt:write`
- `geo.monitoring:run:create`
- `geo.monitoring:run:read`
- `geo.monitoring:run:cancel`

每个接口使用 `require_module_access("geo_monitoring", ...)`。前端隐藏按钮不构成安全边界。

## 8. 证据与指标契约

V0.2 先验证数据可追溯性，不先做复杂的品牌语义评分。

- 每个 sample 保存完整原始 response（脱敏后）及解析器版本。
- 每个 source 保存原始 URL、规范化 URL、域名、标题、摘要、顺序、证据来源类型。
- 每个 answer citation 保存回答片段 offset、source ID、provider 原始 annotation。
- 搜索结果没有被模型引用时，不能计入“模型引用”指标。
- 从正文提取的 URL 不得伪装成供应商引用。
- 不同 surface_kind / sampling_method / model / region / prompt_version 的样本不得合并为同一个趋势序列。
- 缺少来源 metadata 时显示“未返回可验证来源”，不能显示“无引用”之外的虚构细节。

V0.3 再按产品需求定义提及率、推荐率、官网引用率、推荐位置与成功率；V0.2 不提前输出未经验证的评分。

## 9. 安全与合规

- API key 不进入数据库明文、应用日志、错误详情、前端配置或 Git。
- 记录供应商、端点、地区、模型、工具版本和隐私条款审核结果。
- 对 prompt、response 和 evidence 设定租户隔离、保留期限、导出和删除策略。
- 若未来自行抓取 URL，必须另建 SSRF 防护层：拒绝私网/回环/链路本地地址、重定向逐跳校验、DNS 重绑定防护、协议白名单、内容长度与超时限制；V0.2 不实现任意 URL 抓取。
- 只采集用户授权的品牌/站点与允许使用的数据；遵守供应商服务条款、版权、robots 与来源展示要求。
- 供应商服务不可用时返回明确错误；不能 fallback 到另一个 provider 后仍标记成原 provider。

## 10. V0.2 退出标准

- 两个模型联网 API 通过 mock transport contract tests。
- 一个独立 Search API 通过 schema / error / cost tests。
- 完整的 source 与 citation 分离、raw payload 可追溯。
- Sample worker 在网络调用期间不持有 DB transaction / row lock。
- 租户 RLS、无 tenant scope、跨租户读取和重复执行测试通过。
- Retry、unknown_outcome、预算拒绝、密钥脱敏测试通过。
- CI、迁移、OpenAPI drift、Compose smoke 通过。
- 真实 API smoke test 仅在用户批准供应商、key、地区和费用上限后执行。
