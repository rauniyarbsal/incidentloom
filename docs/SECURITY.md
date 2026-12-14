# Security

See the [README](../README.md) for the system overview and
[Architecture](ARCHITECTURE.md) for component boundaries. This document records security
assumptions, implemented controls, and residual risks. The detailed threat analysis is maintained
in the [Threat model](THREAT_MODEL.md).

## Security assumptions

- Authenticated users act through an organization membership and assigned role.
- PostgreSQL is authoritative for identity, authorization, incident data, and accepted artifacts.
- Qdrant is a rebuildable projection; Redis is not part of the correctness boundary.
- Evidence, runbooks, retrieved text, external links, and generated output are untrusted input.
- Model providers and their credentials are external trust boundaries.

## Implemented controls

### Identity and sessions

- Passwords are hashed with Argon2.
- Access tokens are short-lived.
- Refresh tokens are random, stored as hashes, rotated on use, and sent in HTTP-only cookies.
- Refresh and logout require a matching CSRF token.

### Authorization and tenant isolation

- Application services enforce role capabilities.
- Repository queries include organization predicates for tenant-owned data.
- Administrative operations require an admin role.
- Qdrant queries include organization filters, and results are hydrated and authorized from
  PostgreSQL before presentation.
- Runbook visibility and citation access are revalidated at read time.

### Request and worker safety

- Request bodies, pagination, evidence, timeline, and search inputs are bounded.
- Shared-access deployments apply bounded Redis-backed rate limits to login, mutation, search, semantic-search, and
  AI-generation paths, plus fail-closed provider-level budgets for external embedding calls while preserving PostgreSQL keyword fallback.
- The transactional outbox uses leases, bounded retries, dead-letter handling, and idempotent
  handlers.
- Structured logs include correlation data and redact common secret, token, and content fields.

### AI and retrieval

- Provider keys are supplied through environment configuration and are not returned through APIs.
- Retrieval is organization-scoped and constrained by role visibility.
- Retrieved content is treated as data rather than instructions.
- Generated briefings require source citations and explicit uncertainty.
- Generated output cannot mutate incident lifecycle or evidence; acceptance creates a separate
  artifact.

### Deployment configuration

- Wildcard credentialed CORS is rejected.
- Deployed environments require HTTPS origins, secure cookies, and an explicit signing secret.
- Managed deployment verification checks TLS-enabled data services and required provider
  credentials.
- Production requires explicitly configured embedding and generation providers.
- Provider calls use bounded timeouts, and dependency failures preserve authoritative incident
  workflows.

## Residual risks

- Evidence may contain credentials or personal data. Automated secret detection, retention
  policies, and field-level encryption are not yet implemented.
- Malicious retrieved text may still influence a model despite source-bounded prompts and citation
  checks.
- Database row-level security is not enabled; tenant isolation currently depends on application
  and repository enforcement.
- Ambiguous provider failures may duplicate billable work where provider idempotency is
  unavailable.

No formal compliance certification or third-party security audit is claimed.

## Review triggers

Revisit the [Threat model](THREAT_MODEL.md) before adding external integrations, file uploads, new
model providers, cross-region replication, or changes to tenant boundaries. Deployment-specific
controls are documented in [Deployment](DEPLOYMENT.md).
