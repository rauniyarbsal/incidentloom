# Portfolio narrative

## Why this was built

Incident response data is usually fragmented across alerts, chat, dashboards, tickets, and memory. IncidentLoom explores how to create a durable investigation record first, then layer retrieval and responsible AI on top without surrendering operator control.

## Engineering problem and decisions

The system had to enforce tenant isolation, model lifecycle concurrency, preserve append-only history, execute asynchronous work reliably, and retrieve from both authoritative and projected stores. It uses layered FastAPI services/repositories, PostgreSQL transactions, ETags, a transactional outbox with safe claims and retries, and Qdrant as a rebuildable projection. Next.js and TanStack Query provide typed investigation workflows and explicit async states.

AI arrived after identity, services, incidents, evidence, knowledge, search, and worker foundations. That ordering made grounding and citations concrete. Briefings run asynchronously, require structured sections, validate citations against PostgreSQL, disclose uncertainty, and require human acceptance. They never change incident state.

## Technical challenges and trade-offs

- At-least-once delivery favors reliability but requires idempotent handlers.
- Qdrant improves conceptual retrieval but cannot be trusted for authorization or current metadata.
- Deterministic local providers make demos/tests reproducible but do not represent production model quality.
- A single Compose deployment contract is approachable; managed production services and scale testing remain future work.
- User-facing branding changed to IncidentLoom while legacy package, environment, database, and migration identifiers remain to avoid risky churn.

## What I learned

Responsible AI is mostly systems engineering: trusted boundaries, provenance, failure handling, authorization, observability, and human workflow design. Building the non-AI platform first exposed the right interfaces and made safety properties testable.

## Concise interview demo

“I’ll start with a seeded checkout incident. The timeline is immutable, evidence is structured, and lifecycle changes use optimistic concurrency. Keyword search uses PostgreSQL; semantic search uses Qdrant but rehydrates from PostgreSQL. A briefing request enters the transactional outbox, the worker retrieves bounded authorized context, and the provider returns a cited draft. I can inspect every source and accept a snapshot, but the AI cannot change status or evidence.”

## Resume bullet drafts

- Built a Docker-first incident intelligence reference implementation with Next.js, FastAPI, PostgreSQL, Redis, Qdrant, organization-scoped RBAC, and optimistic concurrency.
- Designed a transactional outbox worker with safe PostgreSQL claims, bounded exponential retry, dead-letter recovery, correlation IDs, and idempotent handlers.
- Implemented authorized keyword/semantic retrieval and asynchronous cited AI briefings with PostgreSQL hydration, uncertainty disclosure, and human acceptance.
- Developed deterministic demo/reset workflows, threat modeling, immutable production-image smoke tests, and full backend/frontend quality gates.

These bullets describe implemented behavior, not traffic scale, commercial adoption, or formal production certification.
