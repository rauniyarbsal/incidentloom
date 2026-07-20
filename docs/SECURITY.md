# Security model

IncidentLoom uses defense in depth appropriate for a reference implementation.

> IncidentLoom is a portfolio reference implementation using synthetic data. Do not enter confidential, proprietary, credential, or production incident information.

- Every domain query is organization-scoped and role capabilities are checked in application services.
- Passwords use Argon2. Refresh tokens are random, stored hashed, rotated, and delivered in HTTP-only cookies. Refresh/logout require a matching CSRF token.
- Access tokens are short-lived. Production requires secure cookies, explicit CORS origins, a non-local signing secret, and configured embedding/AI providers.
- Provider keys are environment secrets and are never returned through APIs. Structured logging redacts common secret/token/content fields.
- Qdrant is a projection. Queries always include organization filters and results are rehydrated and authorized from PostgreSQL.
- AI citations are revalidated before display; unpublished runbooks remain hidden from viewer/responder roles.
- AI output is an explicitly uncertain draft. Acceptance snapshots it as an artifact and cannot mutate incident lifecycle or evidence.
- The public demo account is always a responder. Backend capability checks deny Operations, outbox, semantic-index administration, runbook administration, and reset execution; matching frontend routes redirect non-admin users.
- Public-demo mutations and search use bounded Redis-backed rate limits, while PostgreSQL remains authoritative. Request, timeline, evidence, and pagination sizes are bounded.
- Demo/production configuration rejects wildcard credentialed CORS, insecure cookies, localhost origins, default signing secrets, public signup, and an admin demo identity.

Operational evidence may itself contain credentials or personal data. The application currently relies on responder discipline and log redaction; automated evidence secret scanning and field-level encryption remain future hardening. See [Threat model](THREAT_MODEL.md).

No formal compliance certification or third-party security audit is claimed.
