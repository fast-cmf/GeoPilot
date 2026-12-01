# GeoPilot V0.2：实施任务与验收清单

- 日期：2026-11-30
- 状态：实施中（Phase 1–3 已实现；Phase 4–7 待完成）
- 关联：[供应商矩阵](./geo-v0.2-provider-matrix.md)、[采集架构](./geo-v0.2-monitoring-architecture.md)
- 分工原则：任务按 Worker 职责边界拆分；当前会话没有可调用的独立 Codex Worker 执行器，不能声称已并行启动真实 Worker。实际代码变更将按明确文件边界顺序执行，完成一组后再交接下一组。

## 1. 交付目标

V0.2 交付一个可在本地和 CI 中运行的 GEO 采集 PoC：

- Qwen DashScope grounded API adapter。
- Perplexity Agent API adapter。
- DeepSeek Search / Fetch API adapters（独立搜索与网页正文，不是模型回答）。
- 统一任务、样本、来源、引用、usage 和 cost 结构。
- 异步 Worker，短事务领取任务、事务外请求、独立事务保存结果。
- 租户隔离、预算熔断、重试与不确定计费处理。
- 默认只运行 mock tests；真实供应商调用需单独批准。

## 2. Worker 分工边界

| Worker | 职责 | 允许修改的范围 | 交付 |
| --- | --- | --- | --- |
| Worker A — Architecture / ADR | 维护供应商矩阵、采集边界、TenantOwned 注册契约、ADR | `docs/geo-v0.2-*`、`docs/adr/0015-*`、ADR 索引 | 已评审设计、决策和接口契约 |
| Worker B — Platform tenancy contract | 为业务模块提供稳定 TenantOwned model registration / Tenant UoW 公共契约 | `backend/app/modules/contracts.py`、`backend/app/platform/public_api`、`backend/app/platform/web_api.py`、相关测试 | 不让 Platform 反向导入业务 ORM 的隔离机制 |
| Worker C — GEO domain / persistence | 建立 GEO 模块、模型、迁移、Repository、API | `backend/app/modules/geo_monitoring/**`、`editions/geo.yaml`、模块注册组合根、迁移 | 可迁移、可授权、可租户隔离的模块 |
| Worker D — Provider adapters | 实现 Qwen、Perplexity、DeepSeek adapter 与统一解析 | `backend/app/modules/geo_monitoring/infrastructure/providers/**`、provider fixtures | 原始结果、引用、usage、成本字段准确解析 |
| Worker E — Runtime / QA | Worker 任务领取、重试、预算、Compose、RLS 与端到端验收 | GEO worker、受影响 Compose/CI、测试目录 | 可恢复的异步任务和安全回归报告 |

说明：以上是任务边界，不表示当前环境已创建多个独立 Agent。若后续可用真正的 Worker 执行器，再按此边界分派；否则由当前开发流程串行执行并逐项 review。

## 3. 实施顺序

### Phase 0 — 设计与事实核对

- [x] 检查 PR #1 已合并至 main。
- [x] 检查当前 GEO Edition 仍仅包含 Platform。
- [x] 调研 OpenAI、Anthropic、Gemini、Qwen、DeepSeek、Perplexity 官方 API。
- [x] 区分模型联网 API、独立搜索 API、消费端人工抽样。
- [x] 明确 Perplexity 新项目使用 Agent API，不新建 Sonar adapter。
- [x] 发现 Platform tenant UoW 的静态模型列表不能由 Platform 直接 import GEO ORM。
- [ ] 团队/产品确认 Proposed ADR-0015 和 V0.2 采集口径。

### Phase 1 — Platform tenancy contract（P0）

- [x] 在 `app.modules.contracts` 增加不依赖 SQLModel 的 `TenantOwned` marker。
- [x] 为 `ModuleDefinition` 增加 `tenant_owned_models` 声明；业务模型继承 marker 并提供 tenant_id 列。
- [x] 由组合根按当前 Edition 收集并注册启用模块模型；Build Manifest 不序列化模型类型，Platform 不 import GEO ORM。
- [x] 在 `platform.web_api` 暴露稳定 TenantUnitOfWork 工厂，供模块 Worker / Schedule / CLI 使用。
- [x] 扩展 Platform Tenant UoW，使已注册 ORM models 的自动 criteria、flush 归属校验与 PostgreSQL RLS 使用同一个可信 tenant scope。
- [x] 为新注册机制增加重复注册、未注册、错误模型和跨租户负向测试。
- [x] 验证 `app_runtime` 角色无 tenant scope 时无法读写 GEO 表。
- [ ] 验证 GEO API、Worker 与 Schedule 在真实运行链路中使用相同租户隔离边界（Worker 尚未交付）。

退出门禁：业务模块可声明自己的 tenant-owned ORM 模型，Platform 无反向依赖，隔离测试在 app_runtime 真实角色下通过。

### Phase 2 — GEO module skeleton（P0）

- [x] 创建 `geo_monitoring` 模块目录与 ModuleDefinition。
- [x] 将 `geo_monitoring` 加入 `editions/geo.yaml`，不启用其他无关业务模块。
- [x] 新建 `geo` schema 与独立 Alembic namespace。
- [x] 建立 prompt、run、sample、provider_attempt、evidence 五类表。
- [x] 所有 GEO 表设置 tenant_id、RLS、FORCE RLS、索引与唯一约束。
- [x] 增加 permission prefix、menu 声明和 API 路由访问检查。
- [x] 增加迁移 upgrade、manifest、module boundary 和 RLS 测试。

退出门禁：GEO Edition 可空库迁移、启动、模块访问检查通过；其他 Edition 不装配 GEO 模块。

### Phase 3 — Provider contract & mock adapters（P0）

- [x] 定义 ProviderRequest、ProviderResult、ProviderCapabilities、ProviderUsage。
- [x] 分离 SearchResult 与 AnswerCitation。
- [x] 定义来源类型：provider_search_result、provider_answer_citation、text_extracted_url、manual_observation。
- [x] 使用 httpx.MockTransport 为 Qwen DashScope 编写 fixture 测试。
- [x] 使用 httpx.MockTransport 为 Perplexity Agent API 编写 fixture 测试。
- [x] 使用 httpx.MockTransport 为 DeepSeek Search/Fetch 编写 fixture 测试。
- [x] 测试缺失来源、空结果、未知模型、限流、超时、错误 JSON、usage 字段缺失。
- [x] 测试原始 payload 保存与密钥脱敏。
- [x] 测试 citation offset、source index 和 URL normalization 不生成虚假数据。

退出门禁（已通过）：无供应商 API key 时，所有 adapter contract tests 可重复通过；PR #4 的 Backend、Frontend、Module Editions、Docker Compose、Release Supply Chain 五项工作流全部通过。

### Phase 4 — Async Monitor Worker（P0）

- [ ] API 创建 Run / Sample 后在短事务中提交。
- [ ] Worker 使用 FOR UPDATE SKIP LOCKED 领取任务并设置租约。
- [ ] 提交 claim transaction 后再调用外部 API。
- [ ] Provider 请求完成后通过新的 Tenant UoW 保存结果。
- [ ] 实现 queued / leased / running / succeeded / retry_wait / failed / unknown_outcome 状态机。
- [ ] 实现 lease timeout 恢复和 worker 重启恢复。
- [ ] 对不确定的已发送请求不自动重复计费。
- [ ] 保证重复处理不会重复创建 Evidence、累计 usage 或汇总 Run。

退出门禁：集成测试模拟 Worker 在调用前、调用后、保存前崩溃；重启后状态和费用记录不重复。

### Phase 5 — Cost / Budget / Security（P0）

- [ ] provider pricing version 配置化，不把价格硬编码在 adapter。
- [ ] 保存 reported / estimated / unknown cost status。
- [ ] 保存 token、search、fetch、模型 ID、供应商 request ID 和 duration。
- [ ] 增加 tenant / run budget preflight。
- [ ] 增加最大 token、搜索次数、超时和并发限制。
- [ ] 429 遵循 Retry-After；其它错误按可重试分类处理。
- [ ] API key 只由运维环境变量注入；日志、错误和 API 响应不得泄露密钥。
- [ ] SSRF 防护保持为独立未来任务，V0.2 不实现任意 URL 抓取。

退出门禁：预算超限时不发请求；超时后的 unknown_outcome 不会盲目重复调用；日志无密钥。

### Phase 6 — API / OpenAPI / CI（P0）

- [ ] 实现 Prompt CRUD 的最小读写 API。
- [ ] 实现 Monitor Run 创建、列表、详情、取消 API。
- [ ] 所有路由执行 `require_module_access("geo_monitoring", permission)`。
- [ ] 生成 GEO 专属 API client 并检查 OpenAPI drift。
- [ ] 增加跨租户读写负向 API tests。
- [ ] 增加 Compose geo-monitor-worker service。
- [ ] 增加健康检查、worker backlog 和失败指标。
- [ ] 运行 Backend、Frontend、Module Editions、Docker Compose、E2E、Release Supply Chain 全套 CI。

退出门禁：PR 所有 required checks 通过；无业务 API 越权、无跨租户泄漏。

### Phase 7 — 真实 API smoke（需另行批准）

- [ ] 用户确认供应商、账号/工作空间、区域和具体模型。
- [ ] 用户提供安全配置好的 API key（不通过聊天消息或 PR）。
- [ ] 先确认供应商账单余额、配额、工具费和模型费。
- [ ] 用户批准单次请求数量与最高费用。
- [ ] 执行每个已批准 provider 一条 smoke sample。
- [ ] 对照供应商控制台用量，核实 usage / cost 口径。
- [ ] 将真实 smoke 结果与 mock tests 分开记录。

未获得批准前不执行本阶段。

## 4. V0.2 验收矩阵

| 类别 | 场景 | 通过标准 |
| --- | --- | --- |
| Provider | Qwen / Perplexity / DeepSeek fixture | 按各自协议解析，不丢来源、usage 与错误 |
| Evidence | SearchResult 与 AnswerCitation 分离 | 搜索结果不会自动计入模型引用 |
| Evidence | 回答正文含 URL 但无 citation metadata | 标记 text_extracted_url / unverified |
| Tenant | Tenant A 访问 Tenant B 的 run/evidence | 数据库 RLS 和 API 双重拒绝 |
| Worker | 两个 worker 并发 claim 同一队列 | 一个 Sample 同时最多一个有效 lease |
| Worker | provider 请求期间检查数据库锁 | 不持有长事务/行锁 |
| Retry | 429 + Retry-After | 退避并尊重等待时间 |
| Retry | 发送后超时、provider idempotency unknown | unknown_outcome，不盲目重复计费 |
| Budget | 预算不足 | 调用前拒绝，不产生 provider 请求 |
| Security | API key 进入日志/错误/响应 | 测试确认脱敏 |
| Build | GEO Edition | 只装配 Platform + geo_monitoring |
| Regression | 其它 Edition / Platform | 无 GEO 路由、迁移或权限泄漏 |

## 5. 当前状态（2026-12-01）

- **Phase 1 — Platform tenancy contract：** 已实现 TenantOwned 注册、Edition 组合根注册、公开 Tenant UoW 工厂及 app_runtime RLS 验证；GEO Worker / Schedule 的真实运行链路仍待 Phase 4。
- **Phase 2 — GEO module skeleton：** 已实现 GEO Edition、geo schema、五类租户表、RLS / FORCE RLS、权限、API、迁移和隔离测试。
- **Phase 3 — Provider contract & mock adapters：** 已实现统一 ProviderRequest / Result / Capabilities / Usage 契约；Qwen DashScope、Perplexity Agent、DeepSeek Search / Fetch adapters；SearchResult 与 AnswerCitation 分离；URL 规范化；httpx.MockTransport fixtures。没有供应商密钥时即可执行测试。
- **PR #2：** 架构与 Platform / GEO 基础，Draft，尚未合并。
- **PR #3：** Prompt 版本与 Monitor Run 管理，Draft，依赖 PR #2，尚未合并。
- **PR #4：** Provider adapters 与 fixture tests，Draft，依赖 PR #3；五项 GitHub Actions 工作流与七项 required checks 全部通过（head `1fd4623`）。

尚未实现 Async Monitor Worker、预算熔断、Pricing Registry、生产 Provider 配置和 GEO 前端业务页面。没有执行任何真实供应商请求，也没有验证真实费用。真实 API smoke 仍需用户另行批准供应商、账号、区域、请求数量和费用上限。
