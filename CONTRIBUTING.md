# Contributing to IncidentLoom

Start with the [README](README.md) for the system overview and
[Architecture](docs/ARCHITECTURE.md) for component boundaries. This document defines the
engineering workflow and review expectations.

## Before opening a change

- Use an issue for reproducible defects, architecture questions, or proposals that need agreement
  before implementation.
- Keep each pull request focused on one problem and avoid unrelated cleanup.
- Never commit secrets, credentials, or real incident evidence.

## Engineering boundaries

1. Preserve the domain, application, infrastructure, and interface boundaries documented in
   [Architecture](docs/ARCHITECTURE.md).
2. Keep FastAPI routes thin. Transport validation belongs in interface schemas; business rules
   belong in application or domain code.
3. Keep persistence in repositories and make organization scope explicit in every tenant-owned
   query.
4. Commit authoritative writes and outbox events in the same PostgreSQL transaction. Asynchronous
   handlers must remain idempotent.
5. Treat Qdrant as a rebuildable projection and hydrate authorized results from PostgreSQL.
6. Treat retrieved operational text and generated output as untrusted. Preserve source validation,
   citations, uncertainty, and explicit human acceptance.
7. Do not rename the `signalops` package, `SIGNALOPS_` environment prefix, migration revisions, or
   deployed infrastructure identifiers without a compatibility plan.

## Development workflow

1. Follow the local setup in the [README](README.md#local-development).
2. Add or update tests with the implementation.
3. Include an Alembic migration for schema changes and verify both upgrade behavior and seed
   idempotency.
4. Update API or operating documentation when contracts, configuration, or failure behavior
   change.
5. Run the relevant quality gates before requesting review.

## Quality gates

```bash
make test
make lint
make typecheck
```

For container or deployment changes, also run:

```bash
make build-prod
make smoke-prod
```

## Pull request expectations

A pull request should:

- explain the problem, approach, and relevant tradeoffs;
- identify tests and verification performed;
- call out migrations, configuration changes, and compatibility concerns;
- keep generated files and unrelated formatting changes out of the diff.

## Frontend hydration

Do not suppress hydration warnings to conceal nondeterministic markup or browser-extension
mutations. Reproduce unexpected attributes in a clean browser profile before changing application
code. The root `suppressHydrationWarning` is limited to the element updated by `next-themes`;
browser APIs belong in effects or event handlers, and locale-formatted values should render after
client data resolves.
