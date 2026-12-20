# Architecture

IncidentLoom is layered: Next.js presents the investigation workflow; FastAPI routes delegate to application services; repositories enforce organization-scoped persistence; PostgreSQL is authoritative; the transactional outbox drives worker-side indexing and cited AI generation; Redis is non-authoritative; Qdrant is a rebuildable projection.

The `signalops` Python package, `SIGNALOPS_` environment prefix, migration revision IDs, Compose service names, and database defaults are intentionally unchanged. Renaming them would break imports, deployed configuration, migration history, scripts, and local volumes without improving user-facing cohesion. A future namespace migration should use aliases and an explicit compatibility window.

## Context and component view

```mermaid
flowchart LR
  U["Engineers and managers"] --> W["Next.js web"]
  S["Signal producers"] --> A["FastAPI API"]
  W --> A
  A --> P[("PostgreSQL")]
  A --> R[("Redis")]
  A --> Q[("Qdrant")]
  A --> O["OpenAI-compatible provider"]
  R --> K["Async worker"]
  K --> P
  K --> Q
  K --> O
  A --> T["Telemetry collector"]
  K --> T
```

The web application is the user interface, not a second business backend. FastAPI owns authentication, authorization, validation, orchestration, and public contracts. PostgreSQL is authoritative. Redis provides ephemeral queue/cache/rate-limit primitives. The worker handles retryable long-running work. Qdrant is a rebuildable semantic projection. The AI adapter is an outbound boundary, never imported by domain code.

## Service boundaries

Begin as a modular monolith plus worker. Modules are `identity`, `organizations`, `services`, `incidents`, `ingestion`, `search`, `intelligence`, and `audit`. Each module has domain entities/policies, application use cases and ports, infrastructure adapters, and thin transport handlers. Modules communicate through application interfaces and durable outbox events rather than accessing one another's tables ad hoc.

This preserves transactional simplicity and local developer experience while retaining extraction seams. Independent microservices are unjustified until ownership, scale, or release cadence demonstrates a boundary.

## Request flow

For a normal mutation:

1. The edge assigns or propagates a request ID and applies coarse rate/size limits.
2. The API authenticates the session and resolves organization membership.
3. A route parses the transport model and calls one application use case.
4. The use case authorizes the action, applies domain policy, and commits repository changes plus an outbox record in one transaction.
5. The response returns a resource representation and `ETag`; the worker later consumes outbox work.

For an investigation briefing:

1. The API authorizes access, enforces per-principal minute/daily quotas, and atomically records one active `queued` generation (enforced by a PostgreSQL partial unique index per organization and incident) plus an `ai.briefing_requested` outbox event.
2. The worker claims the job, loads bounded direct incident context tagged with PostgreSQL-derived provenance (`target_incident`, `shared_knowledge`, `related_incident`), and retrieves optional organization-filtered semantic sources (`semantic_retrieval`, distinguishing `other_incident` references and conservative `unknown` provenance, continuing with an explicit warning if semantic retrieval is unavailable).
3. It prioritizes target-incident context within the context budget, constructs a versioned prompt (`incident-briefing-v2`) framing incident records as untrusted data with explicit cross-incident attribution rules, and calls the configured provider with a strict `json_schema` contract under Redis provider RPM/TPM/RPD budgets (`SIGNALOPS_AI_PROMPT_VERSION` must match active provider instructions).
4. Required section types and supplied source citations are validated before persisting `draft_content` or marking the generation `failed` with a sanitized error; SSE streams status, citations, warnings, and completion/error events from PostgreSQL.
5. Generated drafts never mutate incidents directly; draft review is read-only before explicit human acceptance creates an `incident_artifact`, and unaccepted drafts remain session-local across UI reloads.

## Event and indexing data flow

```mermaid
sequenceDiagram
  participant Producer
  participant API
  participant DB as PostgreSQL
  participant Worker
  participant Vector as Qdrant
  Producer->>API: POST normalized event + Idempotency-Key
  API->>DB: event + timeline entry + outbox (transaction)
  API-->>Producer: 202 processing resource
  Worker->>DB: claim outbox job
  Worker->>Worker: redact, chunk, enrich
  Worker->>Vector: upsert vectors with tenant payload
  Worker->>DB: mark indexed / record failure
```

Outbox polling (running in a standalone worker process or opt-in inside FastAPI `lifespan`) avoids a database/queue dual-write. Workers claim with execution-scoped leases, retry transient failures with exponential backoff and jitter, and move exhausted jobs to a dead-letter state for operator replay. Single-instance in-process workers pause polling when free-tier web containers sleep and recover pending work on restart under at-least-once semantics. Qdrant points store database identifiers and authorization metadata, never become a source of truth.

## Backend layers

- Domain: dependency-free entities, value objects, lifecycle policies, and domain errors.
- Application: use cases, transaction boundary, repository/provider/clock/ID ports, authorization orchestration.
- Infrastructure: SQLAlchemy, Redis, Qdrant, provider, hashing, and telemetry adapters.
- Interfaces: FastAPI routes, middleware, schemas, dependency wiring, and worker entry points.

Pydantic request/response objects do not become domain models. SQLAlchemy models remain infrastructure concerns. Repositories express aggregate-oriented operations, not generic CRUD.

## AI and retrieval design

The provider ports expose narrow capabilities such as `generate`, `embed_documents`, and `embed_query`; they do not leak vendor SDK types. Prompt templates are versioned, tested assets. Context assembly and provider adapters enforce character and completion-token bounds alongside strict schema and section-type validation. Every presented citation references a valid UUID from the supplied, organization-scoped context; responses with malformed or unauthorized citations fail validation before persistence rather than being silently stripped, and external provider failures never fall back silently to synthetic deterministic output.

```mermaid
flowchart TB
  subgraph Indexing["Document indexing"]
    direction TB
    R["Incident records<br/>(transactional outbox)"] --> I["Indexing service"]
  end

  subgraph Retrieval["Semantic search"]
    direction TB
    Req["Search query<br/>(authorized request)"] --> S["Search service"]
  end

  E["Embedding provider<br/>(vectors · usage controls)"]
  Q[("Qdrant<br/>Version-checked vectors")]
  P[("PostgreSQL<br/>Hydration and RBAC")]
  Out(["Authorized results"])

  I -->|"Document vectors"| E
  I -->|"Store vectors"| Q
  S -->|"Query vector"| E
  S -->|"Similarity search"| Q
  Q -->|"Candidate IDs"| P
  S -.->|"Keyword fallback<br/>(when enabled)"| P
  P --> Out
```

Provider input passes through redaction and size controls. Prompts treat retrieved content as untrusted data to mitigate prompt injection. No provider receives credentials, performs application authorization, writes incident state, or invokes operational tools. Evaluation includes retrieval relevance, citation validity, unsupported-claim rate, latency, cost, and regression fixtures.

## Frontend architecture

### Routes and purpose

| Route | Purpose |
| --- | --- |
| `/login` | Establish a session |
| `/` | Operational overview: active incidents, service health summary, recent activity |
| `/incidents` | Filterable incident queue and saved URL state |
| `/incidents/new` | Explicit incident creation workflow |
| `/incidents/[id]` | Command view: header/status, impact, services, timeline, evidence, briefing panel |
| `/services` | Searchable ownership and tier catalog |
| `/services/[id]` | Service metadata, runbook links, and incident history |
| `/search` | Keyword and semantic exploration with mode/fallback disclosure |
| `/settings/profile` | User preferences |
| `/settings/organization` | Members, roles, retention, and AI provider controls |
| `/admin/audit` | Authorized audit-log review |

The authenticated shell uses a left navigation, top command/search bar, environment indicator, and a main content region. Incident detail prioritizes status, impact, ownership, and the event timeline; AI is a secondary, collapsible workspace.

### Component and state boundaries

Server Components provide the shell and initial read-heavy data where appropriate. Client Components handle filters, forms, graph/timeline interactions, streaming, and optimistic UI. Feature folders own their UI, API client hooks, schemas, and tests; reusable primitives remain presentation-only.

- TanStack Query owns remote server state, cache invalidation, pagination, mutations, and retries.
- URL search parameters own shareable filters and tabs.
- React Hook Form plus shared generated/derived schemas owns form state and validation.
- Small local component state owns transient presentation state.
- No global store is introduced until genuinely cross-cutting client state appears.

React Flow is reserved for an evidence/service relationship view after it proves useful; it is not the primary incident UI. Recharts supports compact trends. Framer Motion is limited to informative transitions and respects reduced motion.

## Security and observability

Authorization is deny-by-default at the application boundary and reinforced in repository queries with organization identifiers. Passwords use a memory-hard hash. Refresh tokens are stored as hashes, rotated, revocable, and delivered in secure HTTP-only same-site cookies; state-changing cookie-authenticated requests receive CSRF protection. Public ingestion uses separately scoped, hashed API keys and replay-resistant idempotency.

Logs are structured and redact secrets/content by default. OpenTelemetry correlates browser/API/worker activity. Metrics cover HTTP latency/error rate, DB pool saturation, queue lag, retry/dead-letter counts, indexing freshness, provider latency/errors/tokens, and citation validation. Liveness means the process runs; readiness checks only dependencies required to accept its workload.

## Failure behavior

- PostgreSQL unavailable: API is not ready; no authoritative writes are accepted.
- Redis unavailable: queued enrichment and distributed rate-limit features degrade; core reads/writes continue where safe.
- Qdrant unavailable/stale: semantic search falls back to PostgreSQL keyword search and labels the mode.
- AI provider unavailable: incidents and evidence remain usable; drafts fail with a retryable, correlation-bearing error.
- Worker backlog: accepted jobs expose delayed state; alerts fire on age, not only count.
