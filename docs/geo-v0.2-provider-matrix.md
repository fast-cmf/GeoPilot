# GeoPilot V0.2：供应商与采集渠道评估

- 调研日期：2026-11-30
- 适用版本：V0.2 采集 PoC
- 状态：已完成公开文档调研；API 账号、地域可用性、商业条款和真实调用尚未验证
- 产品优先级：国内市场优先，海外渠道按验证结果逐步开放

## 1. 先区分三类数据面

GEO 监测的“渠道”不能只用模型名称表示，至少要区分：

| 类型 | 含义 | 能证明什么 | 不能证明什么 |
| --- | --- | --- | --- |
| `model_grounded_api` | 模型 API + 官方联网搜索/grounding 工具 | 某个 API 模型在该供应商检索机制下生成的回答、搜索调用和可返回的来源 | 不能证明消费端 App 对同一问题给出相同答案 |
| `search_results_api` | 独立搜索 API，返回网页结果 | 搜索供应商对查询返回的网页、标题、摘要、排序 | 不能证明某个 AI 模型实际阅读、引用或推荐了这些网页 |
| `consumer_surface_sample` | 经授权的消费端人工抽样 | 指定时间、地区、账号状态下消费端界面实际显示的内容 | 不能自动推广到其他账号、地域、订阅等级或时间 |

每条样本必须同时保存 `surface_kind`、`retrieval_provider`、`generation_provider`、`model_id`、`sampling_method`。不允许将独立搜索结果伪装成模型引用，也不允许把 API 结果标注为 ChatGPT/Gemini/Claude 消费端实测。

## 2. 供应商能力矩阵

| 供应商 / 产品 | API 类型 | 可获取的证据 | 公开计费信息（调研时） | 初步判断 |
| --- | --- | --- | --- | --- |
| OpenAI Responses + `web_search` | 模型联网 API | `web_search_call`、搜索动作、消息中的 URL citation annotations | 新集成使用 Responses API `web_search`，Web Search 每 1,000 次调用 US$10，检索内容 token 按模型输入价格计费；旧版 `web_search_preview` 对部分非推理模型为 US$25/1,000 次 | 海外候选；不能等同 ChatGPT 网页端搜索 |
| Anthropic Messages + `web_search` | 模型联网 API | 搜索结果来源、引用；支持域名 allow/block、`max_uses` | Claude API 每 1,000 次搜索 US$10，另计模型 token | 海外候选；模型需通过 API capability 确认支持 |
| Gemini API + Google Search grounding | 模型联网 API | `groundingMetadata`、搜索查询、来源 chunks、回答片段与来源映射 | Gemini 3 及更新模型：每月共享 5,000 次免费搜索请求，之后 US$14/1,000；默认每日上限 1,500 次 | 海外候选；必须保存原始 metadata，不能凭回答文本补造来源 |
| 阿里云百炼 Qwen + DashScope 联网搜索 | 模型联网 API | DashScope 协议支持 `search_info` 来源列表和 citation markers；支持 `turbo`、`max`、`agent` 等策略 | 当前检索页未给出可直接核实的统一搜索单价；按模型、地域和搜索策略另行核价 | **国内 PoC 首选**；优先使用 DashScope 原生协议，避免 OpenAI 兼容协议丢失来源字段 |
| DeepSeek Search & Fetch API | 独立搜索 / 抓取 API | Search 返回结构化网页结果；Fetch 返回页面 Markdown 内容 | 中文官方价格：Search、Fetch 各 ¥5/1,000 次成功请求 | **辅助搜索源**；结果不是 AI 回答或模型引用 |
| Perplexity Agent API | Agent / 模型联网 API | typed output 中的 `search_results`、回答消息、工具步骤；可选择多个模型家族 | Web Search standard US$2.50/1,000 次；Fast US$1/1,000 次；模型 token 另计 | **海外 PoC 首选**；Sonar API 已到迁移节点，新项目使用 Agent API |
| Perplexity Search API | 独立搜索 API | 排序网页结果 JSON、摘要、域名/语言/日期过滤 | standard US$5/1,000 次成功请求；Fast US$1/1,000 次 | 可作为独立搜索证据源，不是 Perplexity App 的逐字复刻 |
| Perplexity Monitor API | 供应商托管的定时监测 API | Search / Page / Agent 三类 monitor；每次 run 保存筛选后的 `changes`、`target_errors`、usage 和状态 | Search：US$1/1,000 次成功 run；Page：US$1/1,000 个计费 URL；Agent：按 Agent API 计费 | 可做后续发现与告警；不作为首期可比样本基线，因为它跨 run 保存状态并输出变化结果 |

价格为公开列表价快照，不是报价或 GeoPilot 实际账单；供应商可能调整价格、配额和地区可用性。上线前必须重新核对控制台、合同和账单口径。

## 3. 供应商要点与限制

### 3.1 OpenAI

- 新集成优先使用 Responses API 的 `web_search` 工具。
- 搜索动作出现在 `web_search_call`；回答消息提供 URL citation annotations，可用于建立回答片段到来源 URL 的映射。
- 若监测必须确保执行搜索，应使用强制工具选择，而不是只把工具加入请求后假定模型一定会搜索。
- 搜索工具费与模型 token 费分开记录。
- API 生成结果只能标记为 OpenAI API grounded sample，不标记为 ChatGPT 消费端实测。

官方资料：
- [Web Search tool](https://developers.openai.com/api/docs/guides/tools-web-search)
- [API pricing](https://platform.openai.com/pricing/)

### 3.2 Anthropic

- Messages API 使用版本化 server tool；当前官方文档示例为 `web_search_20260318`，旧版 `web_search_20250305` 仅提供基础搜索能力。工具支持 `max_uses`、`allowed_domains`、`blocked_domains` 等限制，具体能力须按 tool version 和托管平台核验。
- 响应中的 server tool usage 会暴露搜索请求数；引用来源按工具返回数据保存。
- 应在运行前检查目标模型的 `capabilities.server_tools.web_search.supported`，不能假定所有模型或托管平台都支持。
- 搜索费为每 1,000 次 US$10，另计检索内容 token。

官方资料：
- [Claude web search tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool)

### 3.3 Gemini

- Google Search grounding 由模型决定是否调用搜索；启用工具不代表每条问题必然搜索。
- `groundingChunks` 保存来源，`groundingSupports` 将回答片段映射到来源索引；`webSearchQueries` 记录执行的查询。
- 只有真实返回的 grounding metadata 才能作为来源证据。metadata 缺失时，标记为无可验证来源，不允许从模型回答中猜 URL。
- Google 对 grounded result 有来源展示要求；产品 UI 需要在上线前完成条款核对。
- Gemini 3 及更新模型的 Search grounding 价格为每月 5,000 次共享免费请求，之后 US$14/1,000；默认每日 1,500 次上限。模型 token 费用另计。

官方资料：
- [Grounding with Google Search](https://ai.google.dev/gemini-api/docs/google-search)
- [Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing)

### 3.4 Qwen / 阿里云百炼

- 支持 OpenAI 兼容 Chat Completions、Responses、DashScope 原生协议和 Anthropic 兼容协议，但不同协议的能力不完全相同。
- DashScope 原生协议支持搜索策略、强制搜索、来源列表、citation markers、限定站点和 freshness 等能力。
- OpenAI 兼容 Chat Completions 不支持返回完整搜索来源与角标；Responses API 会返回 search sources，但不自动插入 DashScope 的 citation markers。
- `agent` 策略会多轮调用搜索与模型；具体支持模型随版本变化。不能把模型别名视为永久能力。
- 官方文档列出北京、新加坡等部署区域及模型差异；实际账号、工作空间部署范围仍需验证。
- 本 PoC 采用 DashScope 原生协议，以免丢失来源信息。模型与搜索策略价格尚未从公开检索页确认，先使用 mock contract tests，不执行真实付费请求。

官方资料：
- [百炼联网搜索](https://help.aliyun.com/zh/model-studio/web-search/)

### 3.5 DeepSeek

- Search API：`POST /v1/tools/search`，返回结构化网页结果；Fetch API：`POST /v1/tools/fetch`，返回页面 Markdown。
- Search/Fetch 使用 DeepSeek API Bearer key；Search 可选返回正文，Fetch 有域名级 QPS 限制。
- 中文官方页面列出的 Search 与 Fetch 单价均为 ¥5/1,000 次成功请求；只有成功并产生结果的请求计费。
- 2026-11-18 起，模型服务端工具触发的 web search / fetch 不再单独按工具调用收费，模型 token 仍计费；这与客户端直接调用 Search/Fetch API 的收费口径不同。
- DeepSeek Search 不支持图片搜索。
- 在 GeoPilot 中，它只作为独立搜索证据源，除非另行调用模型联网接口并拿到可验证的模型回答与引用。

官方资料：
- [网页搜索与抓取](https://api-docs.deepseek.com/zh-cn/guides/search/)
- [Search API pricing](https://api-docs.deepseek.com/quick_start/pricing/)

### 3.6 Perplexity

- Sonar Chat Completions 已于 2026-09-27 进入退役节点；新项目使用 Agent API。不要新建 Sonar API adapter。
- Agent API 使用 `input` / typed `output`，来源结果在 `search_results` 项，回答在 `message` 项。
- Agent API 的模型目录覆盖 OpenAI、Anthropic、Google、xAI、Z.AI、DeepSeek、Moonshot、NVIDIA 和 Perplexity。必须分别记录检索服务提供方与实际生成模型提供方。
- Agent API Web Search standard 为 US$2.50/1,000 次调用，Fast 为 US$1/1,000 次；模型 token 另计。
- Perplexity Search API 是独立搜索服务，standard 为 US$5/1,000 次成功请求，Fast 为 US$1/1,000 次；一次成功的 `POST /search` 即一个计费单位，一个请求最多可带五个 query。
- Perplexity Monitor API 可托管定时 Search、Page 或 Agent monitor；每个 monitor 只能有一种 target 类型，首次 run 异步立即开始，后续由供应商调度。它跨 run 保存状态以识别变化，结果保存在 `changes`，run history 保留 90 天。Monitor API 的 Search 为 US$1/1,000 次成功 run，Page 为 US$1/1,000 个计费 URL，Agent 仍按 Agent API usage 计费。
- Monitor API 适合后续做发现与告警，不适合作为 V0.2 标准化 GEO 采样基线：状态化变化检测不等同于每次独立、可比的完整回答快照。
- Agent API / Monitor API 结果不能冒充 Perplexity 消费端网页/移动 App 的结果。

官方资料：
- [Sonar to Agent API migration](https://docs.perplexity.ai/docs/agent-api/migrate-from-sonar/overview)
- [Perplexity API pricing](https://docs.perplexity.ai/docs/getting-started/pricing)
- [Perplexity Monitor API overview](https://docs.perplexity.ai/docs/monitors/overview)

## 4. V0.2 PoC 选择

### 首批两个模型联网渠道

1. **Qwen DashScope grounded API**：国内优先，采用原生协议并验证来源列表、引用标记、搜索策略、usage 和错误返回。
2. **Perplexity Agent API**：海外对照，验证 typed output、搜索结果、模型来源、工具调用计数和成本。

### 一个辅助搜索渠道

3. **DeepSeek Search API**：只验证独立 Search/Fetch 的结构化结果、成功计费口径和域名限制；不得将结果混算为模型回答。

### 暂缓

- OpenAI Responses、Anthropic Messages、Gemini grounding：纳入后续适配器，先完成契约统一和成本模型；不是因为技术上不可接入，而是避免首轮 PoC 同时维护过多差异协议。
- Consumer UI：不通过自动化登录、验证码绕过、反爬或非授权方式采样。未来如有授权测试账号，先做人工抽样和规则核对。
- Perplexity Monitor API：保留为 V0.3 可选发现/告警集成；其状态化 `changes` 不能代替独立、同口径的模型回答快照。

## 5. 进入真实调用前的门禁

- 用户明确批准要使用的供应商、账号、地区和费用上限。
- API key 通过安全渠道配置，不进入 Git、日志、截图或 PR。
- 先跑 mock transport 和 schema fixture 测试。
- 先执行单条、低预算、可追踪的 smoke sample；确认账单和响应结构后再开放批量。
- 对未知计费结果、超时后可能已被供应商接收的请求，不自动重试并重复扣费。
- 保存调用时间、模型快照、端点、API 版本、采样模式、搜索工具使用次数、token、供应商 request ID、估算/报告成本和 pricing version。
