# Threat model

## Assets and boundaries

Authoritative incident, identity, evidence, and artifact data lives in PostgreSQL. Qdrant contains rebuildable organization-tagged projections. Redis is not used for correctness. Browser, API, worker, providers, and retrieved content are separate trust boundaries.

| Threat | Implemented mitigation | Residual risk / action |
|---|---|---|
| Cross-tenant SQL access | Organization predicates in repositories; tenant principal dependency; isolation tests | Add database row-level security before multi-tenant hosting |
| Refresh-token theft/replay | Hashed rotated sessions, HTTP-only/SameSite cookies, bounded lifetime | Add device/session management and anomaly alerts |
| CSRF | Double-submit token on cookie-authenticated refresh/logout | Review SameSite policy for any future cross-site frontend |
| Provider/API-key exposure | Environment injection, no API reflection, structured-log redaction | Use a managed secret store and rotation in deployment |
| Secrets inside evidence | Content is not logged; external links are rendered, not fetched server-side | Add secret/PII detection, retention policy, and optional encryption |
| Prompt injection in evidence/runbooks | Retrieved text is treated as data; versioned prompt demands source-bounded output; citations and human review | Model providers can still follow malicious text; add adversarial evaluations and stronger structured-output validation |
| Malicious external links | Links require explicit user navigation and do not trigger backend fetches | Add URL policy, warning UI, and allow/deny lists |
| Cross-tenant Qdrant leakage | Mandatory organization filter plus PostgreSQL hydration/authorization | Add negative integration tests against a real Qdrant instance and collection-level monitoring |
| Stale/unauthorized citations | Source IDs are revalidated against PostgreSQL and runbook visibility at read time | Accepted artifacts intentionally preserve snapshots; label removed sources in a future artifact viewer |
| AI overconfidence | Prominent warning, required uncertainty, citations, no direct mutation, explicit acceptance | Continue model-specific evaluations; never present draft as root cause certainty |
| Worker duplication/retry | Transactional outbox, safe claims, leases, bounded retry/dead-letter, idempotent handlers | Provider billing may duplicate after ambiguous network failure; add provider idempotency keys where supported |
| Operations endpoint misuse | Admin capability required; organization-scoped results | Add stronger audit retention and deployment network controls |
| Denial of service | Bounded pagination, input lengths, worker batches, provider timeouts, Docker health checks | Add gateway rate limits, request-body caps, quotas, and load tests before public exposure |

## Review triggers

Revisit this model before external integrations, public deployment, new AI providers, file uploads, cross-region replication, or changes to tenant boundaries.
