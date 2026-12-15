# IncidentLoom Agent Instructions

Stable engineering conventions, architectural boundaries, and workflow rules for coding agents maintaining IncidentLoom.

## Documentation Entry Points

Read these repository documents before making architectural, security, or operational changes:

- [README.md](README.md) — system overview, stack, quick start, and design summary
- [CONTRIBUTING.md](CONTRIBUTING.md) — engineering workflow, boundaries, and PR expectations
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — component topology, layer boundaries, and failure modes
- [docs/API.md](docs/API.md) — implemented REST/SSE endpoints and problem-detail contract
- [docs/DATABASE.md](docs/DATABASE.md) — PostgreSQL schema, Redis key design, and Qdrant projection model
- [docs/SECURITY.md](docs/SECURITY.md) & [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) — security controls, assumptions, and review triggers
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) & [docs/OPERATIONS.md](docs/OPERATIONS.md) — release units, cross-domain auth, and recovery runbooks
- [docs/PUBLIC_DEMO.md](docs/PUBLIC_DEMO.md) — public demo restrictions, reset guards, and known limitations
- [docs/decisions/README.md](docs/decisions/README.md) — Architecture Decision Records (`ADR-001` through `ADR-008`)
- [docs/DESIGN_SYSTEM.md](docs/DESIGN_SYSTEM.md) & [docs/VISUAL_REVIEW.md](docs/VISUAL_REVIEW.md) — frontend tokens, accessibility, and UI review checklist

## Local Maintenance Records

When present in the local workspace (excluded from Git via `.git/info/exclude`), read and maintain:

- `.maintenance/STATUS.md` — living baseline, confirmed issues, blockers, pending approvals, and verification state
- `.maintenance/MAINTENANCE_LOG.md` — chronological record of significant investigations, decisions, changes, and verification results

Update these files at meaningful milestones (recording objective, confirmed findings and root causes, architectural decisions and trade-offs, branch/commit/PR references, verification results, limitations, recovery notes, and next approvals). Keep `STATUS.md` focused on current state rather than duplicating historical log entries. Separate confirmed facts from hypotheses, never fabricate results, and never store secrets, credentials, or private connection strings. Keep `.maintenance/` excluded from version control without modifying the public `.gitignore`.

## Architectural Boundaries & Conventions

- **Frontend / Backend separation:** `frontend/` (Next.js + React + TypeScript + TanStack Query) is the presentation layer only (`src/app/api/health/route.ts` proxies readiness). FastAPI (`backend/src/signalops/`) owns authentication, authorization, validation, orchestration, and public API contracts.
- **Modular monolith + worker:** Domain modules share one FastAPI codebase and a separate worker runtime (`signalops.interfaces.worker`). Dependencies point inward:
  - `domain/` — dependency-free entities, enums, lifecycle rules, and domain errors
  - `application/` — use cases, transaction orchestration, and abstract ports
  - `infrastructure/` — SQLAlchemy repositories, Redis rate limiter, Qdrant HTTP store, password/JWT security, AI/embedding providers, and `Settings`
  - `interfaces/` — thin FastAPI routes, Pydantic schemas, middleware, error handlers, and operational CLIs
- **Compatibility invariants:** Do not rename the `signalops` Python package, `SIGNALOPS_` environment prefix, existing Alembic revision IDs, Compose service names, or database defaults without an explicit migration and compatibility plan.
- **Authoritative datastore & projections:** PostgreSQL is the sole source of truth. Commit domain mutations and `outbox_events` in the same transaction; worker handlers must remain idempotent under at-least-once `SKIP LOCKED` delivery. Treat Qdrant as a rebuildable semantic projection and always rehydrate and re-authorize search results from PostgreSQL.
- **Database migrations:** Schema changes require an Alembic migration in `backend/migrations/versions/`; verify both upgrade behavior and `signalops.interfaces.seed` idempotency.

## Security & Tenant Isolation

- **Organization scoping:** Every tenant-owned query and Qdrant filter must explicitly include `organization_id`. Enforce role capabilities in application services (`viewer`, `responder`, `admin`).
- **Authentication & CSRF:** Passwords use Argon2; access tokens are short-lived memory-only JWTs; refresh tokens are SHA-256 hashed, rotated, and stored in HTTP-only cookies with reuse revocation. Cookie-authenticated `/auth/refresh` and `/auth/logout` require double-submit `X-CSRF-Token` validation.
- **Demo safety & fail-closed behavior:** In `SIGNALOPS_DEMO_MODE=true`, Redis-backed `DemoRateLimiter` intentionally fails closed (`503 rate_limit_unavailable`) when Redis is unreachable. Never disable authentication, CSRF protection, authorization, tenant isolation, or rate limiting, and never introduce insecure fallbacks.
- **AI safety:** Treat evidence, runbooks, and model outputs as untrusted data. Preserve source-bounded prompts, PostgreSQL citation revalidation, uncertainty warnings, and explicit human acceptance before creating incident artifacts.
- **Public repository hygiene:** Never commit secrets, passwords, API keys, tokens, database URLs, or real incident data. Sanitize all GitHub issues, PRs, and committed documentation.
- **Non-destructive recovery:** Before migrations or configuration changes, verify the last known working state, target boundaries, and verification criteria. Prefer non-destructive fallback and rollback; never assume `git revert` reverses persisted database or vector state, and never delete collections, replay dead-letter events, or reset databases without explicit approval.

## Development & CI Verification

Use the Docker-first workflow defined in `Makefile`, `compose.yaml`, and `.github/workflows/ci.yml`:

```bash
make up          # Start local stack
make migrate     # Apply Alembic migrations
make seed        # Seed deterministic local data
make reindex     # Queue semantic indexing
make test        # Backend pytest (+coverage) and frontend vitest
make lint        # Backend ruff check and frontend eslint
make typecheck   # Backend mypy (strict) and frontend tsc --noEmit
make build-prod  # Build immutable production containers
make smoke-prod  # Run production-like Compose readiness smoke test
```

CI (`.github/workflows/ci.yml`) also enforces formatting checks not covered by `make lint`:

```bash
docker compose run --rm --no-deps api ruff format --check src tests
docker compose run --rm --no-deps frontend npm run format:check
```

Ensure local verification runs against actual repository source files (rebuild images or check bind mounts when dependencies/Dockerfiles change) and never alter CI workflows merely to silence failing checks. Report exact commands run, outcomes, and any skipped or blocked checks.

### Local Resource Efficiency

- Reuse existing repositories, Docker images, and test infrastructure; clean up temporary scratch scripts, diagnostic outputs, and ephemeral containers after extracting verified findings.
- Avoid duplicate worktrees, unnecessary rebuilds, redundant external API calls, or indiscriminate Docker pruning, and avoid disrupting existing Compose workloads.

## Issue, Branch & PR Workflow

Follow an issue-driven lifecycle for defects, improvements, and documentation updates:

`Issue -> Investigation -> Root cause -> Proposed solution -> Approval -> Branch -> Implementation -> Verification -> Pull Request -> Review -> CI -> Approved merge -> Deployment verification -> Issue closure`

- **Public communication:** Use plain, direct, technically accurate prose in issues, PRs, commits, and docs. Document decisions, trade-offs, verified behavior, and known limitations; keep private infrastructure identifiers, raw logs, account quotas, and internal maintenance history out of public repository content.
- **Documentation synchronization:** When architecture, behavior, configuration, or deployment state changes, update affected `docs/` files, diagrams, and `README.md` in the same workflow, distinguishing implemented, locally tested, and deployed capabilities.
- **Issues:** Use sanitized, structured problem reports (problem, observed vs. expected, reproduction steps, impact, confirmed evidence, root cause/hypotheses, proposed scope, acceptance criteria). Track unrelated problems separately.
- **Branches:** Create focused branches (e.g., `fix/...`, `docs/...`) only when changes are ready to implement.
- **Pull Requests:** Reference the linked issue, explain problem/rationale/tradeoffs, list affected components, include regression tests, report actual verification results, and note deployment considerations. Use closing keywords (e.g., `Closes #...`) only when the PR fully resolves the issue. Infrastructure-only incidents do not require artificial code PRs; document resolution in the issue and local maintenance records.

## Approval Boundaries

Do **not** perform any of the following without explicit user approval:

- Modify application code before root cause and proposed approach are approved
- Commit changes, push branches, open/publish GitHub issues or PRs, merge, rebase, reset, or rewrite Git history
- Deploy services, modify cloud environment variables or infrastructure, rotate credentials, or reset/reseed deployed databases

## Multi-Agent Coordination & Handoff

- Operate as a single primary engineering/maintenance agent unless independent review or specialized investigation materially improves quality.
- Before starting work, a new agent must read `AGENTS.md`, `CONTRIBUTING.md`, `docs/ARCHITECTURE.md`, `docs/decisions/README.md`, and `.maintenance/STATUS.md` / `.maintenance/MAINTENANCE_LOG.md` (if present).
- Never make concurrent edits on the same working tree; use isolated branches or worktrees when parallel implementation is needed.
- Leave clear handoff notes in `.maintenance/STATUS.md` and `.maintenance/MAINTENANCE_LOG.md` at the end of meaningful sessions.
