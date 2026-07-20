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

## Designed or prepared, not deployed

Managed secrets, ingress/TLS, backups, centralized telemetry, rate limiting, load/resilience testing, external security review, and a concrete cloud target are documented deployment requirements.

## Explicitly out of scope

Chat, arbitrary model tools, autonomous remediation, external monitoring integrations, postmortem generation, service graphs, infrastructure metrics dashboards, enterprise SSO, invitations, billing, and mobile clients. Any future expansion requires evidence of user need and a new safety/architecture review.
