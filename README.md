# IncidentLoom

**Evidence-grounded incident investigation and operational memory.**

IncidentLoom is an AI-assisted incident investigation platform for reconstructing operational
events through evidence management, operational knowledge retrieval, semantic search, and
human-reviewed investigation briefings.

It combines a typed web application, layered backend architecture, durable asynchronous
processing, and Retrieval-Augmented Generation (RAG) to support evidence-grounded incident
analysis.

Operational records remain authoritative in PostgreSQL, Qdrant serves as a rebuildable semantic
projection, and generated investigation artifacts require explicit human acceptance before
becoming durable incident records.

## Engineering Highlights

- Layered Python backend with domain, application, infrastructure, and interface boundaries.
- Organization-scoped repositories and role-based authorization across every operational query.
- Rotated refresh sessions, hashed credentials and tokens, CSRF protection, and short-lived access
  tokens.
- Incident lifecycle validation, append-only investigation timelines, and ETag-based optimistic
  concurrency.
- Transactional outbox processing with leases, idempotent handlers, bounded retries, and
  dead-letter recovery.
- PostgreSQL keyword search and Qdrant semantic retrieval with explicit fallback behavior and
  authoritative database hydration.
- Retrieval-augmented generation (RAG) with re-authorized citations, bounded context, uncertainty
  disclosure, and human-controlled acceptance.
- Docker-first development, database migrations, deterministic seed data, automated tests, static
  analysis, and container smoke checks.

## Architecture

IncidentLoom is a modular monolith with an outbox worker (run standalone or opt-in inside the API
lifespan): FastAPI coordinates application use cases, PostgreSQL owns authoritative state, the
transactional outbox drives asynchronous work, and Redis and Qdrant remain replaceable
infrastructure concerns.

See [Architecture](docs/ARCHITECTURE.md), [API](docs/API.md),
[Database](docs/DATABASE.md), and [Operations](docs/OPERATIONS.md).

## Project Structure

```text
.
├── backend/
│   ├── src/signalops/
│   │   ├── domain/              # Entities, policies, and domain errors
│   │   ├── application/         # Use cases and infrastructure ports
│   │   ├── infrastructure/      # Database, repositories, providers, and adapters
│   │   └── interfaces/          # FastAPI, worker, seed, and operational entry points
│   ├── migrations/              # Alembic database revisions
│   └── tests/                   # Backend unit and integration tests
├── frontend/
│   └── src/
│       ├── app/                 # Next.js routes and page-level workflows
│       ├── components/          # Shared application shell and UI primitives
│       ├── hooks/               # Query and client-state hooks
│       ├── lib/                 # Typed API clients
│       └── types/               # Frontend API and domain types
├── docs/                        # Architecture, API, security, and operating guides
├── monitoring/                  # OpenTelemetry collector configuration
├── scripts/                     # Repeatable development and verification workflows
├── compose.yaml                 # Local service topology
└── Makefile                     # Docker-first developer commands
```

signalops is the internal Python package implementing the IncidentLoom backend.

Dependencies point inward toward application and domain code; transport, persistence, vector
storage, and model providers are adapters around those boundaries.

## Technology Stack

### Frontend

- Next.js
- React
- TypeScript
- TanStack Query

### Backend

- Python
- FastAPI
- SQLAlchemy
- Alembic

### Data

- PostgreSQL
- Redis
- Qdrant

### AI

- Retrieval-Augmented Generation (RAG) with provenance-aware prompting (`incident-briefing-v2`)
- Native Gemini embeddings (`gemini-embedding-2`, 768 dimensions) and deterministic/OpenAI-compatible embedding adapters
- OpenAI-compatible structured generation (Groq `openai/gpt-oss-20b` in public demo; deterministic local default)

### Infrastructure

- Docker Compose
- Render
- Vercel
- Neon PostgreSQL
- Upstash Redis
- Qdrant Cloud

## Quick Start

### Public deployment

- Email: `demo@incidentloom.app`
- Password: `IncidentLoomDemo2026!`

### Local development

```bash
make up
make migrate
make seed
make reindex
```

Open `http://localhost:3000` and sign in with:

- Email: `admin@incidentloom.local`
- Password: `ChangeMe123!`

## Suggested Evaluation Flow

Start with the seeded incident **“Checkout API elevated error rate after gateway policy
deployment.”**

1. Review its affected services, lifecycle state, timeline, and evidence.
2. Open the associated rollback runbook and related historical incident.
3. Compare keyword and semantic retrieval for terms such as `rollback` and `latency`.
4. Request an investigation briefing, inspect its uncertainty and source citations, and explicitly
   accept the draft as an artifact.
5. Review the outbox and semantic-index operations pages to inspect asynchronous processing.

See the [evaluation guide](docs/DEMO.md) for the complete walkthrough.

## Design Decisions

- **PostgreSQL is authoritative.** Search projections and generated artifacts retain database
  identifiers and are re-authorized before presentation.
- **A modular monolith precedes service extraction.** Transactional consistency and clear internal
  boundaries are favored until scale or ownership requires independent deployment.
- **The outbox closes the database/worker dual-write gap.** Workers use at-least-once processing,
  so handlers are idempotent and failures are replayable.
- **Semantic retrieval degrades explicitly.** Qdrant outages can fall back to keyword search, and
  the response reports which retrieval mode produced each result.
- **AI is advisory.** Retrieved content is treated as untrusted, generated claims require
  citations, and model output cannot mutate incident state.

## Quality Commands

```bash
make test
make lint
make typecheck
make build-prod
make smoke-prod
```

## Security & AI Safety

Tenant filters are applied at repository boundaries. Refresh tokens are hashed, cookie mutations
require CSRF protection, production requires secure cookies and non-deterministic providers, and
citations are re-authorized against PostgreSQL. Retrieved text is untrusted; provider prompts
require source-bounded answers and explicit uncertainty.

See [Security](docs/SECURITY.md) and [Threat model](docs/THREAT_MODEL.md).

## Limitations

The current scope focuses on incident investigation records, operational knowledge retrieval, and
cited briefing workflows. It intentionally excludes external observability and incident-management
integrations, SSO, billing, autonomous remediation, chat, service graphs, metrics dashboards, and
postmortem generation. Local development uses deterministic embedding and generation providers;
external model execution requires explicitly configured providers. In the public demo deployment,
native Gemini embeddings (`gemini-embedding-2`, 768 dimensions) over Qdrant power semantic retrieval,
live structured briefing generation runs via Groq (`openai/gpt-oss-20b`, `incident-briefing-v2`)
behind distributed Redis quota controls, PostgreSQL active-generation concurrency guards, and
citation validation, and an opt-in in-process outbox worker
(`SIGNALOPS_IN_PROCESS_WORKER_ENABLED=true`) handles indexing and queued briefings while awake.
Generated drafts are read-only before explicit human acceptance (no edit-before-accept),
unaccepted drafts are only tracked within the active browser session across page reloads, LLM output
remains probabilistic and requires human verification, and free-tier web instances pause in-process
worker polling while asleep and recover pending work on restart under at-least-once delivery.

Deployment and future work are documented in [Deployment](docs/DEPLOYMENT.md),
[Deployment order](docs/DEPLOYMENT_ORDER.md), and [Roadmap](docs/ROADMAP.md). Interface guidance is
available in the [Design system](docs/DESIGN_SYSTEM.md) and
[visual review checklist](docs/VISUAL_REVIEW.md).

## Contributing

Issues and pull requests are welcome. Use issues for reproducible defects, architecture questions,
and focused proposals. Pull requests should preserve organization scoping and documented layer
boundaries, include tests for changed behavior, and pass the quality commands above.

Review [Contributing](CONTRIBUTING.md) before submitting a change. Do not commit secrets or real
incident data.
