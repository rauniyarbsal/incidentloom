# Data Architecture

## Datastore responsibilities

- PostgreSQL is the source of truth for identity, tenancy, services, incidents, evidence metadata/content, timelines, drafts, audit records, and the transactional outbox. It provides constraints, joins, full-text search, and transactions.
- Redis contains disposable data: job coordination, short-lived cache entries, rate-limit counters, stream connection coordination, and distributed leases. Correctness must not depend on cached values surviving.
- Qdrant contains rebuildable embeddings for authorized semantic retrieval. It is not queried without an organization filter and does not store canonical incident state.

Using all three is justified only by distinct access patterns. The application starts successfully with semantic/AI features degraded if Qdrant is absent; PostgreSQL cannot be optional.

## PostgreSQL conventions

Use UUIDv7 identifiers, `timestamptz` in UTC, lowercase snake_case names, and explicit foreign keys. Mutable tables include `created_at`, `updated_at`, and an integer `version`. Human-facing incident numbers are unique within an organization. Soft deletion is limited to resources where retention/audit requirements demand it; otherwise use explicit lifecycle states.

### Core schema

| Table | Important columns and constraints |
| --- | --- |
| `organizations` | `id`, unique `slug`, `name`, `settings_json`, timestamps |
| `users` | `id`, case-insensitive unique `email`, `password_hash`, `status`, timestamps |
| `memberships` | `organization_id`, `user_id`, `role`; composite PK |
| `refresh_sessions` | `id`, `user_id`, hashed token family, expiry, revoked/last-used timestamps |
| `teams` | `id`, `organization_id`, `name`; unique name per organization |
| `services` | `id`, `organization_id`, `owning_team_id`, `slug`, `name`, `tier`, `status`, links, `version`; unique slug per organization |
| `incidents` | `id`, `organization_id`, `number`, `title`, `description`, `status`, `severity`, impact, commander, lifecycle timestamps, `version`; unique `(organization_id, number)` |
| `incident_services` | `incident_id`, `service_id`, `impact`; composite PK |
| `timeline_events` | `id`, `organization_id`, `incident_id`, `kind`, `occurred_at`, actor/source fields, sanitized payload, immutable `created_at` |
| `evidence_items` | `id`, `organization_id`, `incident_id`, `source_type`, external reference, title, sanitized content, content hash, occurred/index timestamps |
| `ingestion_requests` | `id`, `organization_id`, idempotency key, payload hash, status, error, timestamps; unique key per organization |
| `ai_generations` | `id`, incident/org/user, kind, template/model/provider identifiers, source IDs, status, draft content, usage/latency, timestamps; partial unique index `(organization_id, incident_id)` where `status IN ('queued', 'running')` |
| `incident_artifacts` | `id`, incident/org, type, content, accepted generation ID, author, version, timestamps |
| `audit_log` | append-only `id`, org, actor, action, target, request ID, safe before/after metadata, timestamp |
| `api_keys` | `id`, organization, prefix, secret hash, scopes, last-used/expiry/revocation timestamps |
| `outbox_events` | `id`, aggregate reference, type, versioned payload, available/claimed/published timestamps, attempts, last error |

Timeline events are immutable corrections-by-addition. Audit records avoid unnecessary sensitive payloads. `settings_json` and event payload JSONB accommodate bounded, versioned metadata; fields used for constraints, authorization, or frequent filtering remain typed columns.

### Indexes and search

Every tenant-owned access path begins with `organization_id`. Add composite indexes for active incidents `(organization_id, status, updated_at desc)`, service history, timeline ordering `(incident_id, occurred_at, id)`, unprocessed outbox work, and ingestion idempotency. Partial indexes cover active records. PostgreSQL generated `tsvector` columns with GIN indexes support keyword search over incident/evidence text. Indexes are added from observed query plans, not speculatively.

### Migration and retention policy

Alembic revisions are immutable after merge and use expand/migrate/contract for incompatible changes. CI upgrades an empty database and tests upgrade from the previous release; production migrations run as a one-shot release task, never on every API replica startup. Backups require periodic restore tests. Retention deletes or redacts evidence in PostgreSQL first, emits an outbox deletion, then removes corresponding vectors.

## Redis design

Keys include environment and organization where relevant: `signalops:{env}:rate:{org}:{principal}:{route}`, `cache:{org}:{resource}:{version}`, and worker queue/lease namespaces. Apply TTLs to all cache, rate, and coordination keys. Store identifiers and compact metadata—not authoritative incident documents or refresh tokens. Job payloads contain database IDs; workers reload current state and verify authorization scope.

Queue delivery is at least once. Idempotent handlers, database uniqueness constraints, leases, bounded retry, and dead-letter inspection make duplicates safe. Cache invalidation follows committed outbox events; short TTLs bound stale reads.

## Qdrant design

Use one versioned collection per embedding model/dimension, such as `incident_evidence_v1`, rather than per-tenant collections. Each point has a deterministic ID derived from evidence ID, chunk ordinal, and embedding version. Payload includes `organization_id`, `incident_id`, `service_ids`, `document_type`, `occurred_at`, sensitivity classification, content hash, and database reference.

Only sanitized, bounded chunks are embedded. Document indexing and search queries invoke explicit `embed_documents` and `embed_query` operations so asymmetric retrieval formatting and normalization stay consistent with the configured `SIGNALOPS_EMBEDDING_VERSION` and vector dimensions. `ensure_collection()` validates that existing Qdrant collections match the configured `SIGNALOPS_EMBEDDING_DIMENSIONS` and provisions keyword payload indexes (`organization_id`, `entity_id`, `embedding_version`) before upserts occur. Query filters always include `organization_id` and active `embedding_version` alongside permitted document types; service/time filters are optional. Re-embedding writes a new collection and switches an application-level alias after validation, enabling rollback. A reconciliation job compares content hashes and removes or repairs orphaned points.

## Consistency model

PostgreSQL commits return immediately with projection state such as `pending`. Outbox processing makes Redis/Qdrant projections eventually consistent. Search responses expose index freshness/mode where relevant. There are no distributed transactions: idempotent consumers and reconciliation are the explicit recovery strategy.
