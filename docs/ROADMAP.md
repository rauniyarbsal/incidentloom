# Roadmap and implementation status

## Implemented and tested locally

1. Docker-first engineering foundation and health contract.
2. Organization identity, secure local authentication, refresh rotation, CSRF, and RBAC.
3. Service catalog and organization-scoped ownership.
4. Incident lifecycle, optimistic concurrency, affected services, timeline, and evidence.
5. Runbooks and directional related-incident knowledge.
6. PostgreSQL keyword search.
7. Transactional outbox and retryable worker.
8. Qdrant semantic projection and operational controls.
9. Authorized semantic retrieval with explicit fallback.
10. Asynchronous, cited, human-reviewed AI investigation briefings.
11. IncidentLoom identity, canonical demo, overview/workspace polish, threat model, and immutable production-image smoke contract.

## Deployed vs. pending capabilities

- **Deployed in public demo:** Core workspace workflows, authentication/RBAC with in-session refresh recovery, keyword search, Qdrant semantic collections populated across all five entity types using native Gemini embeddings (`gemini-embedding-2`, 768 dimensions) with explicit keyword fallback, live Groq structured briefing generation (`openai/gpt-oss-20b`, provenance-aware `incident-briefing-v2`) behind distributed Redis quota controls and single-active-generation PostgreSQL concurrency protection, explicit human acceptance, and opt-in in-process FastAPI `lifespan` outbox worker execution (`SIGNALOPS_IN_PROCESS_WORKER_ENABLED=true`).
- **Known demo boundaries and future hardening:** Free-tier web instance sleep pauses in-process worker polling until restart (at-least-once rather than continuous 24/7 execution), draft review is read-only without edit-before-accept, unaccepted drafts remain session-local in the UI across page reloads, LLM output remains probabilistic and requires human verification, and dedicated worker services, centralized telemetry, load/resilience testing, and external security review remain future hardening items.

## Explicitly out of scope

Chat, arbitrary model tools, autonomous remediation, external monitoring integrations, postmortem generation, service graphs, infrastructure metrics dashboards, enterprise SSO, invitations, billing, and mobile clients. Any future expansion requires evidence of user need and a new safety/architecture review.
