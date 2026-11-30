# GeoPilot

**GEO (Generative Engine Optimization) monitoring and optimization SaaS**

GeoPilot is intended for brands, enterprise marketing teams, and SEO/GEO service teams. The product aims to help users observe brand visibility, mentions, recommendations, and cited sources in AI search and generated answers, then turn monitoring evidence into actionable content and website optimization work.

> **Development status (2026-11-30):** The V0.1 GEO-only Platform baseline has been merged into \`main\`. V0.2 is in provider research and monitoring-architecture review. The GEO monitoring business module, real provider adapters, monitoring worker, and GEO dashboard have not been implemented. No paid provider API calls or production deployment have been performed. Planned capabilities must not be described as shipped features.

## Product Scope

### Target capabilities (planned)

- AI search / generated-answer monitoring by brand, prompt, model, region, and time.
- Brand visibility analysis: mentions, explicit recommendations, recommendation position, and trends.
- Citation-source analysis: distinguish search results, model-provided citations, and manual observations.
- GEO optimization workflow: identify content/site issues, create actionable tasks, and re-test using consistent sampling.
- Multi-tenant SaaS: project isolation, permissions, quotas, sampling costs, and audit.

### Implemented today

The current \`geo\` Edition contains Platform only. It provides the administrative foundation needed by future GEO features:

- Authentication, users, tenants, and RBAC.
- Edition composition, module access control, and tenant entitlement foundations.
- System configuration, organization management, audit logs, file service, and notifications.
- PostgreSQL, Alembic, Redis, Docker Compose, OpenAPI generation, and CI baseline.

**No GEO business module is currently implemented.** ERP, Items, CRM, and outsourcing workflows are outside the GeoPilot product scope.

## Roadmap

| Version | Goal | Status |
| --- | --- | --- |
| V0.1 | GEO-only engineering baseline: Platform only; remove ERP/Items product surfaces | Merged |
| V0.2 | Provider collection PoC, unified evidence contract, async jobs, and budget controls | Design review |
| V0.3 | Brand/project/prompt management, scheduled monitoring, dashboard, and raw evidence | Not started |
| V0.4 | Source diagnostics, GEO optimization recommendations, and comparable re-tests | Not started |
| V0.5 | Product website, free checks, pilot customers, and cost validation | Not started |
| V1.0 | Commercial release, plans/usage governance, production security, and recovery drills | Not started |

V0.2 currently evaluates Qwen DashScope grounded API, Perplexity Agent API, and DeepSeek Search API as an independent search-evidence source. Search results, model citations, and consumer-app observations must remain separate. Real provider calls require separate authorization.

## Architecture

GeoPilot uses a **modular monolith with build-time Edition composition**:

- Backend: FastAPI, SQLModel, Pydantic, and Alembic.
- Data: PostgreSQL 17; Redis for caching and controlled ephemeral state.
- Frontend: Vue 3, Vite, TypeScript, and Vue Vben Admin (\`web-antd\`).
- Deployment: Docker Compose and Nginx.
- Security: tenant-scoped UoW, PostgreSQL RLS, restricted runtime DB role, and backend authorization.
- GEO business modules will own their schemas, migration namespaces, provider adapters, jobs, and evidence models; GEO domain models will not be placed in the central Platform directory.

The Edition module set is defined only by \`editions/<edition>.yaml\`. The current \`editions/geo.yaml\` contains Platform only. GEO business modules will be added only after implementation and acceptance.

## Local Development

### Requirements

- Docker Desktop / Docker CLI
- Python 3.14 and uv
- Node.js 22.18+ and pnpm 11.7+

### Docker Compose

\`\`\`powershell
Copy-Item .env.example .env
docker compose up --build
\`\`\`

Default local services:

| Service | URL |
| --- | --- |
| Frontend development server | http://localhost:5174 |
| Backend API | http://localhost:8000/api/v1 |
| API documentation | http://localhost:8000/docs |
| OpenAPI Schema | http://localhost:8000/api/v1/openapi.json |
| Mail preview | http://localhost:1080 |
| Adminer | http://localhost:8080 |

Default administrator credentials are for local development only:

\`\`\`text
Tenant code: default
Email: admin@example.com
Password: changethis
\`\`\`

Before any non-local deployment, change \`SECRET_KEY\`, \`FIRST_SUPERUSER_PASSWORD\`, database passwords, the CORS allow list, and storage credentials.

### Common Validation Commands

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

See the [development guide](./docs/development.md) and [deployment guide](./docs/deployment.md) for local setup and deployment details.

## Documentation

- [GeoPilot Product Requirements](./docs/geopilot-prd-v2.md)
- [V0.2 Provider Capability and Cost Matrix](./docs/geo-v0.2-provider-matrix.md)
- [V0.2 Monitoring Architecture](./docs/geo-v0.2-monitoring-architecture.md)
- [V0.2 Implementation Tasks and Acceptance Criteria](./docs/geo-v0.2-implementation-plan.md)
- [Architecture Decision Records](./docs/adr/README.md)
- [Module Development Guide](./docs/module-guide.md)
- [Repository Agent Development Standard](./AGENTS.md)
- [Development Guide](./docs/development.md)
- [Deployment Guide](./docs/deployment.md)

## Product Principles

- Report only traceable sampling evidence; never fabricate search results or citations.
- Do not present model API outputs as observations from ChatGPT, Gemini, Perplexity, or other consumer products.
- Do not combine data from different models, regions, prompt versions, or sampling methods.
- Do not make paid API calls without approval; never commit API keys to Git.
- Do not bypass CAPTCHAs, access restrictions, or provider authorization boundaries.
