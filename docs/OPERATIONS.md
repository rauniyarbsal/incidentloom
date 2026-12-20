# IncidentLoom operations

## Docker workflows

- `make up`, `make down`, `make logs`: development lifecycle.
- `make migrate`, `make seed`, `make reindex`: schema and deterministic local knowledge.
- `make demo-reset`: guarded destructive local reset; refuses production and remote database URLs.
- `make demo-verify`: non-destructive canonical journey assertions.
- `make test`, `make lint`, `make typecheck`: quality gates.
- `make build-prod`: immutable production target builds without source mounts.
- `make smoke-prod`: isolated production-like Compose readiness test and cleanup.

## Runtime behavior

PostgreSQL is authoritative. Redis is non-authoritative. Qdrant can be rebuilt. The worker claims transactional outbox records with `SKIP LOCKED`, renews leases across multi-item batches (`renew_leases`), releases unstarted claimed items on clean shutdown (`release_events`), and uses bounded exponential backoff, jitter, and dead-letter status. Handlers are at-least-once and must be idempotent. When `SIGNALOPS_IN_PROCESS_WORKER_ENABLED=true`, FastAPI `lifespan` supervises the same `WorkerRuntime` non-blockingly and cancels it after the configured shutdown timeout if an external call is slow.

Structured API logs include request/correlation ID, method, path, status, and duration. Outbox logs include event ID/type, organization, correlation ID, attempt, queue age, and processing duration. Semantic indexing logs outcomes and point counts. AI logs provider/model, latency, token counts when available, citation count, and failure type. Common token/secret/content fields are redacted. Logs deliberately exclude evidence and prompt bodies.

Admin operations pages expose outbox and semantic projection state; they are engineering controls, not a generic monitoring dashboard. The optional `observability` Compose profile starts an OpenTelemetry collector, but centralized storage, dashboards, alert thresholds, database-pool exporters, and production SLOs remain deployment work.

## Failure recovery

- PostgreSQL unavailable: API readiness and worker processing fail; restore the authoritative database first.
- Qdrant unavailable: keyword search remains available; semantic search can explicitly fall back; rebuild after recovery.
- Provider unavailable: generation becomes failed with a sanitized error without incident mutation or silent deterministic fallback; an interrupted `running` generation whose execution lease window expires is transitioned atomically to `failed` on redelivery so a responder may request a new generation.
- Dead-letter event: admin inspects the redacted error and explicitly retries after correcting the cause.
- Projection drift: run `make reindex`; PostgreSQL hydration prevents stale vectors becoming authoritative.

Backup and deployment procedures are in [DEPLOYMENT.md](DEPLOYMENT.md).
