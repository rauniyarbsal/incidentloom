# Deployment contract

IncidentLoom is prepared for manual deployment but is not deployed by repository commands. The portable hierarchy is a private GitHub repository feeding a Next.js frontend, a container API, the same container image as a long-running worker, a trusted scheduled reset job, managed PostgreSQL, managed Redis, and managed Qdrant. Vercel, Render, Neon-compatible PostgreSQL, and Qdrant Cloud are examples, not application dependencies.

## Release units

- **Frontend:** import the monorepo with Root Directory `frontend`; use the standard production Next.js build. Set `NEXT_PUBLIC_API_BASE_URL` and server-only `API_INTERNAL_URL` to the final HTTPS API URL ending in `/api/v1`, `NEXT_PUBLIC_APP_ENV=demo`, `NEXT_PUBLIC_SHOW_DEMO_NOTICE=true`, and optionally `NEXT_PUBLIC_SHOW_DEMO_EMAIL=true` and `NEXT_PUBLIC_DEMO_ALLOW_AI_GENERATION=true` (once backend worker and live provider checks succeed). Never add backend secrets to `NEXT_PUBLIC_*`.
- **API:** deploy `backend/Dockerfile` target `production`. The image binds `${PORT:-8000}`, exposes liveness at `/api/v1/health/live` and dependency readiness at `/api/v1/health/ready`, logs structured events to stdout/stderr, and shuts down gracefully.
- **Worker:** use the same backend production image with command `python -m signalops.interfaces.worker`. It needs no public port. Single-container deployments without a separate worker service may opt in to `SIGNALOPS_IN_PROCESS_WORKER_ENABLED=true` inside FastAPI `lifespan` (`5s` default idle poll interval, bounded batch size `5`, `10s` graceful shutdown budget). In-process execution pauses while a free-tier web instance sleeps and recovers pending work or expired leases after restart; it remains at-least-once rather than uninterrupted 24/7 or exactly-once execution. PostgreSQL outbox processing does not depend on Redis for correctness.
- **Migration/release task:** run `alembic upgrade head` once from the migration image before starting new API/worker replicas. Migrations intentionally do not run on each API startup. Before applying `0010_ai_active_generation_guard` on an existing database, confirm no duplicate `queued`/`running` `ai_generations` exist per `(organization_id, incident_id)`; non-destructive rollback drops the partial index cleanly via `alembic downgrade 0009_ai_briefings`.
- **Scheduled reset:** run `python -m signalops.interfaces.remote_demo_reset` daily with the normal server secrets plus a scheduler-only `SIGNALOPS_DEMO_RESET_AUTHORIZATION` matching `SIGNALOPS_DEMO_RESET_SECRET`.

Production Compose contains no source bind mounts and exists for immutable-image smoke tests, not as a cloud service-discovery contract.

## Managed services

PostgreSQL is authoritative. Supply an SSL-enabled `SIGNALOPS_DATABASE_URL`, set `SIGNALOPS_DEMO_DATABASE_NAME` to its exact path database name, use provider pooling appropriate for asynchronous long-lived processes, run migrations via the release task, and understand the provider's backup/PITR limits. The demo reset identity must have access only to the dedicated demo database; never reuse it for another environment.

Redis is coordination and demo rate-limit storage, not authoritative data. Use a TLS `rediss://` URL where required. Losing Redis may degrade readiness/limits but cannot lose incident records.

Qdrant is a rebuildable projection. Configure an HTTPS URL and backend-only API key, provision network access for API/worker/reset jobs, and run the reindex/drain path after canonical seed. Every vector operation filters by `organization_id`, and search results are hydrated and re-authorized from PostgreSQL.

## Cross-domain authentication

Use sibling custom HTTPS origins where possible, such as `app.example.com` and `api.example.com`; unrelated `vercel.app` and container-host domains may be subject to browser third-party-cookie blocking. Configure the exact frontend origin in `SIGNALOPS_CORS_ORIGINS`, never `*`. Set `SIGNALOPS_COOKIE_SECURE=true`, `SIGNALOPS_COOKIE_SAMESITE=none`, and normally leave `SIGNALOPS_COOKIE_DOMAIN` unset so cookies are host-only. Refresh cookie path remains `/api/v1/auth`; CSRF cookie path is `/`.

Frontend requests use `credentials: include`. A readable CSRF bootstrap endpoint returns a per-session token to the allowlisted frontend; refresh/logout require that token in `X-CSRF-Token` and the matching cookie. Refresh tokens remain HTTP-only, hashed in PostgreSQL, and rotate on every refresh. Access tokens remain memory-only and short-lived. An expired/revoked refresh returns the user to login without persisting tokens.

## Vercel sequence

1. Connect the private GitHub repository and create a Vercel project.
2. Set Root Directory to `frontend` and keep the production Next.js build defaults.
3. Configure only the documented `NEXT_PUBLIC_*` variables.
4. Deploy after the backend HTTPS API URL exists.
5. Add the final Vercel/custom frontend URL to backend CORS.
6. Redeploy frontend if its API URL changes.

`next.config.ts` rejects HTTP or localhost API URLs for demo/production builds. Metadata and the application icon are included in the app directory.

## Required backend demo configuration

Use `SIGNALOPS_ENVIRONMENT=demo`, `SIGNALOPS_DEMO_MODE=true`, an unpredictable signing secret, secure `SameSite=None` cookies, exact HTTPS CORS origins, managed datastore URLs, `SIGNALOPS_DEMO_USER_ROLE=responder`, backend-only demo password/reset secrets, recognized reset guard `incidentloom-public-demo-v1`, the exact demo database name, a real embedding provider (such as `SIGNALOPS_EMBEDDING_PROVIDER=gemini` with `SIGNALOPS_EMBEDDING_GEMINI_MODEL=gemini-embedding-2`, `SIGNALOPS_EMBEDDING_DIMENSIONS=768`, an accurate `SIGNALOPS_EMBEDDING_VERSION`, and `SIGNALOPS_EMBEDDING_GEMINI_API_KEY`), and keep `SIGNALOPS_PUBLIC_SIGNUP_ENABLED=false`. Live AI briefing generation (`SIGNALOPS_AI_PROVIDER=openai`, e.g., Groq-hosted `openai/gpt-oss-20b` at `https://api.groq.com/openai/v1` with `SIGNALOPS_AI_OPENAI_API_KEY`, matching `SIGNALOPS_AI_PROMPT_VERSION=incident-briefing-v2`, and bounded `SIGNALOPS_AI_OPENAI_*` budgets) requires `SIGNALOPS_AI_OPENAI_API_KEY` when enabled; `SIGNALOPS_DEMO_ALLOW_AI_GENERATION=false` remains the safe baseline default prior to enabling both backend and `NEXT_PUBLIC_DEMO_ALLOW_AI_GENERATION=true` after worker and live provider verification.

Run `make deploy-check` manually before provisioning or enabling live generation; it is an operational precheck rather than an automatic web-process startup hook (`Settings` automatically enforces external provider requirements when `SIGNALOPS_DEMO_ALLOW_AI_GENERATION=true` at startup, while `deploy_check` additionally verifies `uq_ai_generations_active_incident` uniqueness/validity in PostgreSQL and bounded quota settings). Use `make provision-demo` once, then configure the worker (standalone or `SIGNALOPS_IN_PROCESS_WORKER_ENABLED=true`) and daily reset. `make verify-demo-deployment` checks both deployed URLs, authentication, canonical content, retrieval, accepted artifact, admin denial, and absent signup without creating data.

See [Public demo](PUBLIC_DEMO.md), [deployment order](DEPLOYMENT_ORDER.md), and [Git release checklist](GIT_RELEASE_CHECKLIST.md).
