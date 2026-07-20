# Contributing to IncidentLoom

IncidentLoom is a reference implementation. Keep changes incident-investigation focused, tenant-safe, Docker-first, and explicit about what is implemented versus designed.

## Development contract

1. Preserve the domain/application/repository/interface boundaries documented in `docs/ARCHITECTURE.md`.
2. Keep FastAPI routes thin and organization scope explicit in persistence queries.
3. Use the transactional outbox for asynchronous side effects.
4. Treat PostgreSQL as authoritative and Qdrant as a rebuildable projection.
5. Treat retrieved operational text and AI output as untrusted. Preserve citations, warnings, and human acceptance.
6. Do not rename the `signalops` Python namespace, `SIGNALOPS_` environment prefix, migration revisions, or existing infrastructure identifiers without a compatibility plan.

Run `make test`, `make lint`, `make typecheck`, and the relevant production/demo verification commands before handing off a change. Never commit secrets or real incident evidence.

## Hydration-warning troubleshooting

If React reports attributes such as `bis_register` or `__processed_*` on otherwise deterministic markup, first search the repository for the exact attribute and reproduce in a clean browser profile with extensions disabled. These attributes are not emitted by IncidentLoom; the Phase 13 investigation reproduced no mismatch in a clean controlled browser and identified browser-extension DOM mutation as the cause. Do not add hydration suppression to application subtrees to conceal extension mutations. The root `<html suppressHydrationWarning>` is intentionally limited to the element that `next-themes` updates before hydration.

Locale-formatted dates render only after authenticated client queries resolve. Browser APIs are used inside effects or event handlers, and neither random values nor time-dependent values are part of the server/client initial markup.
