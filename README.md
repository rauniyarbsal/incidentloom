# IncidentLoom

**Evidence-grounded incident investigation and operational memory.**

IncidentLoom is an AI-assisted incident intelligence platform that helps engineering teams reconstruct incidents, organize evidence, retrieve relevant operational knowledge, and create cited, human-reviewed investigation briefings.

It is a production-grade reference implementation demonstrating full-stack software engineering, distributed systems, retrieval, asynchronous processing, and responsible AI integration. It is not an observability platform, an autonomous SRE agent, or a commercial product.

> **Public demo safety:** IncidentLoom is a portfolio reference implementation using synthetic data. Do not enter confidential, proprietary, credential, or production incident information.

## Why it is different

IncidentLoom centers the investigation record: affected services, immutable timeline events, structured evidence, runbooks, related incidents, keyword and semantic retrieval, and cited AI drafts. PostgreSQL remains authoritative; Qdrant is a rebuildable projection; AI output never changes incident state and only becomes durable after explicit human acceptance.

## Implemented capabilities

- Organization-scoped identity, local authentication, refresh rotation, CSRF protection, and role-based authorization.
- Service catalog, incident lifecycle, optimistic concurrency, evidence, timeline, and operational knowledge.
- PostgreSQL keyword search and Qdrant semantic retrieval with authorized hydration.
- Transactional outbox and at-least-once worker processing.
- Cited, asynchronous AI investigation briefings with deterministic local and OpenAI-compatible providers.
- Admin operations views, structured health behavior, correlation IDs, and redacted structured logs.

## Architecture and stack

Next.js 16, React 19, TypeScript, TanStack Query, FastAPI, Python 3.12, SQLAlchemy, Alembic, PostgreSQL 16, Redis, Qdrant, and Docker Compose. See [Architecture](docs/ARCHITECTURE.md) and [API](docs/API.md).

## Docker-first quick start

```bash
make up
make migrate
make seed
make reindex
```

Open `http://localhost:3000` and sign in with:

- Email: `admin@incidentloom.local`
- Password: `ChangeMe123!`

For a clean local portfolio scenario:

```bash
make demo-reset
make demo-verify
```

`demo-reset` destroys only guarded local Compose data. It refuses production environments and non-local database URLs.

## Canonical demo

The primary incident is **“Checkout API elevated error rate after gateway policy deployment.”** Review its services, chronological investigation, deployment/log/alert evidence, published rollback runbook, and related historical incident. Then compare keyword and semantic search, generate a cited draft, inspect uncertainty and citations, and explicitly accept it as an artifact. The incident lifecycle and evidence remain human-controlled. Full script: [Demo guide](docs/DEMO.md).

## Quality commands

```bash
make test
make lint
make typecheck
make build-prod
make smoke-prod
```

## Security and AI safety

Tenant filters are applied at repository boundaries. Refresh tokens are hashed, cookie mutations require CSRF protection, production requires secure cookies and non-deterministic providers, and citations are re-authorized against PostgreSQL. Retrieved text is untrusted; provider prompts require source-bounded answers and explicit uncertainty. See [Security](docs/SECURITY.md) and [Threat model](docs/THREAT_MODEL.md).

## Screenshots to capture

1. Investigation overview.
2. Canonical incident timeline and evidence.
3. Keyword versus semantic retrieval.
4. Cited AI draft and accepted artifact.
5. Admin outbox and semantic projection views.

## Limitations and deployment status

The implementation is tested locally and has immutable production-image smoke coverage, but it is not deployed and has not undergone an external security review or formal load test. The local provider is deterministic; production requires configured embedding and AI providers. External integrations, chat, autonomous remediation, service graphs, metrics dashboards, SSO, billing, and postmortem generation are intentionally absent.

Deployment contract: [Deployment](docs/DEPLOYMENT.md). Public-demo policy: [Public demo](docs/PUBLIC_DEMO.md). Manual release sequence: [Deployment order](docs/DEPLOYMENT_ORDER.md). Planned work: [Roadmap](docs/ROADMAP.md). Engineering narrative: [Portfolio narrative](docs/PORTFOLIO_NARRATIVE.md).

Interface guidance: [Design system](docs/DESIGN_SYSTEM.md) and [visual review checklist](docs/VISUAL_REVIEW.md).
