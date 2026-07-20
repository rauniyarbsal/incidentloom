# Architecture Decision Records

PostgreSQL remains authoritative; asynchronous side effects use the transactional outbox; Qdrant is an organization-filtered rebuildable projection with PostgreSQL hydration; AI is source-bounded, cited, asynchronous, explicitly uncertain, and human-accepted. The visible product is IncidentLoom while legacy internal namespaces remain for compatibility.

These initial decisions are proposed and become accepted only after the Phase 1 review. Superseded decisions remain in history.

## ADR-001: Modular monolith plus asynchronous worker

**Decision:** Deploy one FastAPI modular monolith and a separately scalable worker. Organize code by business module and clean-architecture boundaries.

**Why:** The domain needs transactional consistency and is initially owned by one team. A separate worker isolates long-running, retryable ingestion/AI work without imposing distributed service complexity.

**Alternatives:** Microservices offer independent scaling/ownership but add contracts, networking, deployment, and consistency costs before evidence exists. A single process is simpler but makes AI/ingestion workloads harm request latency.

**Trade-offs:** API and worker share a release and some Python packages. Modules need automated boundary enforcement to prevent a coupled monolith.

## ADR-002: PostgreSQL authoritative; Redis and Qdrant are projections/support

**Decision:** Store durable business state in PostgreSQL. Use Redis only for ephemeral coordination/cache and Qdrant only for rebuildable semantic vectors.

**Why:** Transactions and constraints protect incident truth; specialized systems handle distinct queue/cache and vector workloads.

**Alternatives:** PostgreSQL `pgvector` would reduce infrastructure and remains a valid simplification if measured retrieval needs are modest. A vector-only/document design weakens relational integrity and auditability.

**Trade-offs:** Three datastores increase operations. The product must remain correct during projection outages and maintain reconciliation.

## ADR-003: Transactional outbox and at-least-once workers

**Decision:** Commit work intent beside domain changes, then publish/process asynchronously with idempotent consumers.

**Why:** It eliminates the database/queue dual-write window and supports repairable delivery.

**Alternatives:** Direct Redis enqueue is simpler but can lose work around failures. Kafka provides stronger streaming infrastructure but is unjustified for MVP scale and operations.

**Trade-offs:** Delivery may duplicate and lag. Handlers, schemas, leases, retries, dead-letter operations, and reconciliation are required.

## ADR-004: REST JSON plus SSE for generation streams

**Decision:** Use resource-oriented REST for commands/queries and SSE for one-way AI token/status streaming.

**Why:** REST/OpenAPI yields understandable contracts and generated clients. SSE matches server-to-browser streaming and reconnect semantics with less machinery than bidirectional sockets.

**Alternatives:** GraphQL could reduce view-specific requests but adds authorization/cache/schema complexity. WebSockets are appropriate for bidirectional collaboration, which is not an MVP requirement.

**Trade-offs:** Some screens make several requests and SSE cancellation is best-effort. Aggregated read endpoints may be introduced after measurement.

## ADR-005: Short-lived access token and rotated cookie refresh session

**Decision:** Authenticate web users with short-lived bearer access tokens backed by hashed, revocable, rotated refresh sessions in secure HTTP-only cookies. Use scoped API keys for ingestion.

**Why:** This limits access-token lifetime, supports session revocation, keeps long-lived credentials out of JavaScript, and distinguishes human and machine access.

**Alternatives:** Server-only opaque sessions simplify revocation and should be reconsidered if no external API clients appear. Long-lived JWTs reduce lookups but make revocation and leakage impact worse.

**Trade-offs:** Refresh rotation, CSRF protection, token-family reuse detection, and careful browser coordination add complexity.

## ADR-006: AI outputs are cited, versioned drafts

**Decision:** Provider-neutral AI produces draft artifacts from authorized, bounded evidence. Outputs include validated citations and require explicit human acceptance.

**Why:** Incident records require provenance and accountability. Provider isolation supports tests, controlled upgrades, and deployments where AI is disabled.

**Alternatives:** Direct provider calls in routes are faster initially but couple business behavior to an SDK and are hard to test. Autonomous updates reduce clicks but create unacceptable authority and hallucination risk.

**Trade-offs:** The workflow is slower and evaluation/redaction/citation infrastructure is substantial. Trustworthiness is favored over novelty.

## ADR-007: Docker is the sole development execution environment

**Decision:** All builds, dependency installs, checks, tests, migrations, and services execute in containers behind repository scripts.

**Why:** It provides reproducible onboarding and CI parity with the stated host requirements.

**Alternatives:** Native toolchains can be faster but create version drift and wider setup support. Dev containers may later improve editor integration while retaining Docker execution.

**Trade-offs:** Filesystem performance, debugging, cache ownership, and image rebuild times require deliberate optimization.

## ADR-008: Trunk-based delivery with immutable artifacts

**Decision:** Protect `main`, use short-lived branches and Conventional Commits, build images once, and promote identical digests across environments.

**Why:** Small integration batches and artifact immutability reduce drift and make rollback/audit clearer.

**Alternatives:** GitFlow supports scheduled release trains but adds long-lived divergence. Environment-specific rebuilds are convenient but cannot prove equivalence.

**Trade-offs:** CI must be reliable and fast, incomplete features need safe flags, and backward-compatible migrations are mandatory.

## Open decisions for review

- Whether reference deployment identity should remain local-only or use an external OIDC provider in MVP.
- Whether measured scale justifies Qdrant over PostgreSQL with `pgvector`; retain Qdrant only if its operational cost is defensible.
- Cloud reference target and infrastructure-as-code tool; defer until the container contract and operational requirements are validated.
- Evidence retention defaults and permitted provider data-handling modes.
