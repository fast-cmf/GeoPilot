# ADR-0015：GEO Provider Sampling 与证据边界

- 状态：Proposed
- 日期：2026-11-30
- 适用产品：GeoPilot GEO SaaS
- 关联：[供应商矩阵](../geo-v0.2-provider-matrix.md)、[V0.2 采集架构](../geo-v0.2-monitoring-architecture.md)、[V0.2 实施计划](../geo-v0.2-implementation-plan.md)

## 背景

不同 AI 厂商提供的联网模型 API、独立搜索 API 和消费端产品不是同一数据面。若只保存一个 engine 字段，或把检索结果直接视为模型引用，会产生不可比较的指标和错误的 GEO 结论。供应商还可能改变 API、模型、搜索策略、来源字段、价格和地区支持。

## 决策（待评审）

1. 每条采样记录必须标识 \`surface_kind\`：
   - \`model_grounded_api\`：模型 API 与官方搜索/grounding 工具。
   - \`search_results_api\`：独立搜索 API。
   - \`consumer_surface_sample\`：未来经授权的消费端人工采样。
2. 分开记录 \`retrieval_provider\`、\`generation_provider\`、\`model_id\`、\`surface_id\`、\`protocol\`、\`region\`、\`sampling_method\` 和 \`prompt_version\`。
3. 搜索结果（SearchResult）、模型明确引用（AnswerCitation）、正文 URL 提取（TextExtractedUrl）和人工观察（ManualObservation）分别存储。
4. 只有供应商明确返回的来源和引用 annotation 才可作为 provider citation evidence；从正文解析出的 URL 必须标记为 unverified。
5. 统一 Provider Adapter 只负责协议与响应解析，不允许将不同供应商数据转换成看似相同但无法追溯的来源结构。
6. 长时间网络请求必须在数据库短事务之外执行；通过持久化 Sample + lease 实现任务领取、重试和恢复。
7. 对供应商可能已接收但客户端超时的调用，若没有明确幂等保证，标记 unknown_outcome，不默认再次发送。
8. 真实供应商调用、预算与账号配置必须有明确授权；无 key 时默认只运行 mock tests。
9. 当前 PoC 优先 Qwen DashScope grounded API、Perplexity Agent API，DeepSeek Search API 作为独立搜索结果源；OpenAI、Anthropic、Gemini 后续按相同契约接入。

## 后果

- 监测报告可以按真实数据面分组，避免 API 结果冒充消费端结果。
- 供应商新增时只需实现 Adapter 和能力声明，不重写任务、证据、租户与成本模型。
- 搜索结果不再自动计入 AI 模型引用率。
- 必须保存供应商原始响应、协议版本、usage 和定价版本，增加少量存储成本。
- 消费端自动化采样被推迟，等待授权、条款和技术能力验证。

## 验收标准

- 同一 prompt 可分别创建 model_grounded_api 和 search_results_api 样本，查询与报表不会混合。
- SearchResult 不会自动生成 AnswerCitation。
- 缺失 provider citation metadata 时不补造 URL 或 citation span。
- Provider Adapter 在 mock transport 下可独立测试。
- Worker 在网络请求期间不持有数据库事务/行锁。
- 未批准真实调用时不会访问供应商 API。
