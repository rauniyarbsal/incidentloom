# Repository Structure

```text
incidentloom/                 # working title; legacy clones may differ
├── .github/
│   ├── workflows/          # CI, security, image build, release
│   ├── CODEOWNERS
│   └── pull_request_template.md
├── backend/                # FastAPI modular-monolith deployable
│   ├── src/signalops/      # domain, application, infrastructure, interfaces
│   ├── migrations/         # Alembic revisions and configuration
│   ├── tests/              # unit, integration, contract
│   └── pyproject.toml
├── frontend/               # Next.js deployable
│   ├── src/app/            # routes and layouts
│   ├── src/features/       # vertical product features
│   ├── src/components/     # shared UI primitives
│   ├── src/lib/            # API client and cross-cutting utilities
│   └── tests/              # component and E2E support
├── worker/                 # worker entry point and worker-specific tests
├── shared/                 # language-neutral contracts, fixtures, schemas
│   ├── openapi/
│   ├── events/
│   └── test-fixtures/
├── docs/                   # product, architecture, runbooks, ADRs
│   ├── decisions/
│   └── runbooks/
├── docker/                 # Docker build contexts/configuration added in Phase 2
├── infra/                  # environment-neutral deployment definitions, later
├── monitoring/             # dashboards, alerts, collector configuration
├── scripts/                # thin Docker-first developer entry points
├── tests/                  # cross-service E2E, resilience, load tests
├── .env.example            # documented non-secret configuration keys
├── compose.yaml            # local platform definition, added in Phase 2
├── CONTRIBUTING.md
└── README.md
```

Only documentation exists in Phase 1; this tree is the target, not empty scaffolding.

`backend` owns the HTTP application and transactional business behavior. Within each business module, dependencies point from interfaces/infrastructure toward application/domain. `worker` is a separate runtime that reuses backend application contracts but has no HTTP concerns. If that coupling becomes awkward, shared worker use cases move to a dedicated Python package—not to the language-neutral `shared` directory.

`frontend` is organized by user capability rather than a global dump of hooks and components. `shared` contains contracts that can be consumed or generated across languages; it must not become a miscellaneous utilities folder. Root `tests` verify deployables together, while unit tests remain beside their owning deployable.

`docker` holds build and container configuration only. `infra` describes deployed environments and must not contain application business rules. `monitoring` version-controls operational intent. `scripts` offers stable, documented commands and delegates execution to containers.

Architectural boundaries will be enforced with Python import rules, TypeScript ESLint boundaries, public package exports, and CI. Generated OpenAPI clients are checked for drift but not hand-edited.
