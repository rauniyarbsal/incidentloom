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

- **Deployed in public demo:** Core workspace workflows, authentication/RBAC, keyword search, Qdrant semantic collections populated across all five entity types via controlled index reconstruction using native Gemini embeddings (`gemini-embedding-2`, 768 dimensions), explicit keyword fallback, and one seeded accepted AI briefing artifact.
- **Implemented locally / pending live enablement:** Live Groq briefing generation (`SIGNALOPS_DEMO_ALLOW_AI_GENERATION=false` on the public demo) and opt-in in-process FastAPI `lifespan` worker execution (`SIGNALOPS_IN_PROCESS_WORKER_ENABLED=false` until deployment configuration enables it, subject to free-tier web instance sleep/restart boundaries; alongside longer-term deployment requirements such as centralized telemetry, load/resilience testing, and external security review).

## Explicitly out of scope

Chat, arbitrary model tools, autonomous remediation, external monitoring integrations, postmortem generation, service graphs, infrastructure metrics dashboards, enterprise SSO, invitations, billing, and mobile clients. Any future expansion requires evidence of user need and a new safety/architecture review.
