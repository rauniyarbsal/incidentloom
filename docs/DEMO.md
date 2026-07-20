# IncidentLoom demo guide

## Prepare

Run `make demo-reset`. This guarded command destroys local Compose data, rebuilds images and datastores, migrates PostgreSQL, seeds the canonical scenario, queues a full semantic rebuild, starts the stack, and verifies the story. Never use it with production credentials or a remote database.

Sign in at `http://localhost:3000` with `admin@incidentloom.local` / `ChangeMe123!`.

## Ten-minute journey

1. On **Overview**, note active incidents, severe impact, recently updated investigations, and affected services.
2. Open **Checkout API elevated error rate after gateway policy deployment**.
3. Review Checkout API and API Gateway ownership and impact.
4. Follow status history, the responder note, and the explicit rollback decision.
5. Inspect deployment, log, and alert evidence.
6. Open **Checkout Gateway Policy Rollback** and the related historical checkout incident.
7. Search `checkout authentication timeout rollback` in keyword and semantic modes. Explain that Qdrant retrieves candidates while PostgreSQL re-authorizes and hydrates them.
8. Generate an AI briefing. Point out queued worker processing, structured sections, uncertainty, and source-linked citations.
9. Accept the draft as an incident artifact. Older accepted artifacts collapse to avoid an uncontrolled stack.
10. Confirm that status, evidence, and lifecycle actions remain human-controlled.

## Reset and verification

- `make demo-verify` is non-destructive and checks the canonical incident, services, status history, evidence types, runbook, related incident, clean artifacts, and projection records.
- `make demo-reset` is the only intentional cleanup path. Normal seed behavior never deletes user-created artifacts.

## Screenshot list

Capture Overview, canonical Investigation/Evidence, Knowledge, semantic search results, cited draft, accepted artifact metadata, outbox operations, and semantic index health.
