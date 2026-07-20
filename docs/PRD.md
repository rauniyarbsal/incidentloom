# Product Requirements Document

**Working title:** IncidentLoom  
**Tagline:** Evidence-grounded incident investigation and operational memory.

IncidentLoom is an AI-assisted incident intelligence reference implementation, not an observability replacement, paging replacement, autonomous SRE agent, startup, or commercial SaaS product.

## Problem statement

During incidents, operational context is fragmented across alerts, dashboards, logs, tickets, and chat. Engineers spend valuable time reconstructing a timeline and later repeat that work for handoffs and post-incident review. Existing observability tools expose signals, but teams still need a durable, vendor-neutral incident record that connects evidence, ownership, decisions, and outcomes.

## Vision and principles

IncidentLoom provides a trustworthy incident workspace: one authoritative incident record, an append-only evidence timeline, fast retrieval of related incidents, and cited AI assistance. It complements observability and paging products. Its core remains useful when AI is disabled.

Product principles:

- Preserve provenance: every assertion can be traced to a person, event, or source.
- Keep humans accountable: AI drafts and suggests; authorized users approve state changes.
- Degrade safely: incident CRUD and keyword search work without Redis, Qdrant, or an AI provider.
- Minimize sensitive data: normalize and redact before persistence or provider calls.
- Prefer operational clarity over feature breadth.

## Users and personas

| Persona | Need | Primary outcome |
| --- | --- | --- |
| On-call engineer | Rapidly assemble evidence and find precedent | Lower time to understanding |
| Incident commander | Track status, ownership, impact, and decisions | A coherent shared operating picture |
| SRE/platform engineer | Analyze recurring failure patterns | Actionable operational learning |
| Engineering manager | Review impact and follow-through | Consistent, auditable post-incident records |

## Functional requirements

### Identity and access

- Local email/password authentication for the reference deployment, with short-lived access tokens and rotated refresh sessions.
- Organization-scoped data and roles: `viewer`, `responder`, and `admin`.
- Audit security-relevant and incident-mutating actions.

### Services

- Register services with name, description, tier, lifecycle status, repository/runbook links, and owning team.
- List and filter services; view their recent incidents and operational metadata.

### Incidents

- Create, view, list, filter, update, assign, acknowledge, resolve, and close incidents.
- Enforce explicit lifecycle transitions: `triggered -> acknowledged -> investigating -> mitigated -> resolved -> closed`; reopening a resolved/closed incident returns it to `investigating` with a reason.
- Record severity, impact, commander, affected services, timestamps, and version.
- Append notes, decisions, status changes, and normalized external events to a chronological timeline.
- Use optimistic concurrency on incident updates to prevent silent overwrites.

### Ingestion and search

- Accept authenticated, idempotent webhook/event ingestion using a documented normalized envelope.
- Process enrichment and embedding asynchronously; expose processing state and failures.
- Support PostgreSQL-backed keyword/filter search for incidents and evidence.
- Add semantic related-incident search when Qdrant is healthy, with deterministic fallback.

### AI assistance

- Stream a cited incident briefing based only on authorized incident evidence and retrieved prior incidents.
- Draft an executive summary, technical summary, and timeline synopsis.
- Display model/provider metadata, generation time, prompt-template version, citations, and warnings.
- Require explicit user acceptance before an AI draft becomes an incident artifact.
- Permit organization administrators to disable provider calls.

## Non-functional requirements

| Area | MVP target |
| --- | --- |
| Availability | Core API target 99.9% monthly in a production deployment; optional AI/search dependencies may degrade independently |
| Performance | p95 under 300 ms for ordinary reads and 600 ms for filtered keyword search at reference scale, excluding streaming AI calls |
| Scale | Design target: 100 organizations, 10k services, 1M incidents, 50M timeline events; validate with load tests before claiming |
| Consistency | PostgreSQL transactions for authoritative writes; eventual consistency for cache, embeddings, and semantic index |
| Security | Tenant isolation, least privilege, hashed passwords, rotated sessions, rate limits, secret injection, input limits, audit log |
| Privacy | Redaction hooks, configurable retention, no raw credentials in evidence, provider opt-out |
| Observability | Structured logs, request/correlation IDs, metrics, traces, queue depth, AI latency/token/error metrics |
| Reliability | Idempotent ingestion/jobs, bounded retries with jitter, dead-letter handling, health/readiness separation |
| Accessibility | WCAG 2.2 AA target; keyboard navigation, focus states, reduced-motion support |
| Quality | Strict type checks, unit/integration/contract/E2E tests, migration checks, pinned dependencies and image scanning |

## MVP scope

MVP includes one organization per user account, RBAC, service catalog, incident lifecycle, evidence timeline, normalized HTTP ingestion, keyword search, semantic related-incident retrieval, cited streaming briefings, accepted AI artifacts, audit logs, and operational health/metrics.

Success indicators are median time from incident creation to first coherent briefing, percentage of AI claims with valid evidence citations, briefing acceptance/edit rate, search success rate, and ingestion processing latency. These measure utility; they are not promises of lower MTTR without controlled evidence.

## Out of scope

- Paging, alert evaluation, metrics/log storage, dashboard replacement, or autonomous remediation.
- Arbitrary code/tool execution by models.
- Native Slack/Teams/Jira/vendor integration marketplace.
- Enterprise SSO/SCIM, cross-region HA, billing, mobile applications, and custom model training.
- Fully automated root-cause determination or postmortem publication.

## Risks and mitigations

- Hallucination: retrieval allowlists, citations, clear draft labeling, acceptance workflow, evaluation corpus.
- Data leakage: organization filters at every repository boundary, authorization before retrieval, redaction, provider controls.
- stale semantic index: database remains authoritative; index status is visible; reconciliation jobs repair drift.
- alert/event floods: size/rate limits, idempotency keys, queue backpressure, retention policies.
- scope creep: integrations consume the normalized ingestion contract rather than entering MVP one by one.

## Acceptance criteria for MVP

A responder can create and progress an incident, associate services, ingest a duplicate-safe external event, search incidents, request a streaming briefing whose citations open the underlying evidence, accept an edited draft, and review all mutations in an audit trail. Core workflows remain available when the AI provider and Qdrant are unavailable.
