# GeoPilot

**GEO（生成式引擎优化）监测与优化 SaaS**

GeoPilot 面向品牌方、企业市场团队和 SEO/GEO 服务团队，目标是帮助用户观察品牌在 AI 搜索与生成式回答中的可见度、提及、推荐和来源引用，并把监测证据转化为可执行的内容与站点优化任务。

> **当前开发状态（2026-11-30）**：V0.1 GEO 专用 Platform 基线已合并到 \`main\`。V0.2 正在进行供应商调研与采集架构评审。当前尚未实现 GEO 监测业务模块、真实 Provider Adapter、监测 Worker 或 GEO 看板；没有进行真实付费 API 调用，也没有生产部署。请勿把规划能力视为已交付功能。

## 产品范围

### 目标产品能力（规划中）

- AI 搜索 / 生成式回答监测：按品牌、问题、模型、地区和时间记录回答。
- 品牌可见度分析：品牌提及、明确推荐、推荐位置及变化趋势。
- 引用来源分析：区分搜索结果、模型明确引用和人工观察，追踪来源域名。
- GEO 优化闭环：识别内容与站点问题，形成可执行任务，并按相同采样口径复测。
- 多租户 SaaS：项目隔离、权限、配额、采样成本和审计。

### 当前已实现

当前 \`geo\` Edition 只装配 Platform，提供 GEO 产品后续需要的后台基础能力：

- 身份认证、用户、租户和 RBAC。
- 模块 Edition、访问控制和租户权益基础。
- 系统配置、组织管理、审计日志、文件服务、通知等 Platform 能力。
- PostgreSQL、Alembic、Redis、Docker Compose、OpenAPI 生成与 CI 基线。

**当前没有 GEO 业务模块。** ERP、Items、CRM 和外包业务不属于 GeoPilot 产品范围。

## 开发路线

| 版本 | 目标 | 状态 |
| --- | --- | --- |
| V0.1 | GEO 专用工程基线：仅 Platform，移除 ERP/Items 业务交付面 | 已合并 |
| V0.2 | Provider 采集 PoC、统一证据契约、异步任务与预算控制 | 设计评审中 |
| V0.3 | 品牌/项目/问题管理、定时监测、看板和原始证据 | 未开始 |
| V0.4 | 信源诊断、GEO 优化建议、同口径复测 | 未开始 |
| V0.5 | 官网、免费检测、试点客户与成本验证 | 未开始 |
| V1.0 | 商业首版、套餐/用量治理、生产安全与恢复演练 | 未开始 |

V0.2 当前优先评估 Qwen DashScope grounded API、Perplexity Agent API，以及作为独立搜索证据源的 DeepSeek Search API。不同 API 搜索结果、模型引用和消费端 App 结果必须分开记录。真实供应商调用须经过单独授权。

## 架构

采用 **模块化单体 + 构建期 Edition 组合**：

- 后端：FastAPI、SQLModel、Pydantic、Alembic。
- 数据：PostgreSQL 17；Redis 用于缓存与受控临时状态。
- 前端：Vue 3、Vite、TypeScript、Vue Vben Admin（web-antd）。
- 部署：Docker Compose、Nginx。
- 安全：多租户 Tenant UoW、PostgreSQL RLS、受限 runtime DB role、后端权限检查。
- GEO 业务模块将拥有独立 Schema、迁移 namespace、Provider Adapter、任务和证据模型；不把 GEO 业务模型放进 Platform 中央目录。

Edition 模块集合以 \`editions/<edition>.yaml\` 为唯一事实源。当前 \`editions/geo.yaml\` 仅包含 Platform；GEO 业务模块完成实现和验收后才会加入。

## 本地开发

### 环境要求

- Docker Desktop / Docker CLI
- Python 3.14、uv
- Node.js 22.18+、pnpm 11.7+

### Docker Compose

\`\`\`powershell
Copy-Item .env.example .env
docker compose up --build
\`\`\`

默认本地服务：

| 服务 | 地址 |
| --- | --- |
| 前端开发服务 | http://localhost:5174 |
| 后端 API | http://localhost:8000/api/v1 |
| API 文档 | http://localhost:8000/docs |
| OpenAPI Schema | http://localhost:8000/api/v1/openapi.json |
| 邮件预览 | http://localhost:1080 |
| Adminer | http://localhost:8080 |

默认管理员凭据仅供本地开发：

\`\`\`text
租户编码：default
邮箱：admin@example.com
密码：changethis
\`\`\`

部署到非本地环境前，必须更换 \`SECRET_KEY\`、\`FIRST_SUPERUSER_PASSWORD\`、数据库密码、CORS 白名单和存储服务凭据。

### 常用验证命令

\`\`\`powershell
pnpm backend:lint
pnpm backend:test
pnpm frontend:typecheck
pnpm frontend:build
pnpm frontend:e2e

pnpm generate:api -- --edition geo
pnpm build:edition -- --edition geo
pnpm migrate:edition -- --edition geo
pnpm reconcile:modules -- --edition geo
\`\`\`

本地独立开发与部署细节见[开发说明](./docs/development.md)和[部署说明](./docs/deployment.md)。

## 文档入口

- [GeoPilot 产品需求文档](./docs/geopilot-prd-v2.md)
- [V0.2 供应商能力与成本矩阵](./docs/geo-v0.2-provider-matrix.md)
- [V0.2 采集架构](./docs/geo-v0.2-monitoring-architecture.md)
- [V0.2 实施任务与验收标准](./docs/geo-v0.2-implementation-plan.md)
- [架构决策记录（ADR）](./docs/adr/README.md)
- [模块开发指南](./docs/module-guide.md)
- [仓库开发规范](./AGENTS.md)
- [开发环境说明](./docs/development.md)
- [部署说明](./docs/deployment.md)

## 产品原则

- 只报告可追溯的真实采样证据，不编造搜索结果或引用。
- 不把模型 API 结果冒充 ChatGPT、Gemini、Perplexity 等消费端产品实测。
- 不混合不同模型、地区、提示词版本和采样方法的数据。
- 未经批准不执行付费 API 调用，不把 API key 提交到 Git。
- 不绕过验证码、访问限制或供应商授权边界。
