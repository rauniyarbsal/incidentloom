# Restricted public demo

IncidentLoom's public workspace is a portfolio reference implementation, not a production incident system.

> IncidentLoom is a portfolio reference implementation using synthetic data. Do not enter confidential, proprietary, credential, or production incident information.

There is no public signup, organization onboarding, or organization creation. The only shared identity is `demo@incidentloom.app`; its password is a backend deployment secret and its role is always `responder`. Showing the email on the login page is an explicit frontend option; the password is never a public variable.

The responder can sign in/out, view overview/incidents/services/published runbooks/evidence/timeline/related incidents/accepted AI artifacts, use keyword and semantic retrieval, create temporary synthetic incidents, add synthetic notes/decisions/evidence, and perform responder lifecycle transitions.

The responder cannot access Operations or semantic-index pages/APIs, retry outbox work, rebuild indexes, administer runbooks, users, memberships, roles, organizations, keys, or configuration, run resets, view secrets, or become admin. The navigation omits admin links, admin pages redirect, and backend application services remain the authoritative enforcement boundary.

The canonical incident includes one accepted, cited, synthetic briefing. It remains visible as a human-accepted artifact. Semantic retrieval uses configured native Gemini embeddings (`gemini-embedding-2`, 768 dimensions) over Qdrant, while live LLM briefing generation remains disabled by default (`SIGNALOPS_DEMO_ALLOW_AI_GENERATION=false`); if enabled later, server-side generation rate limits remain active and provider keys remain backend-only.

The single-service public demo deployment runs the FastAPI web application without a continuously running background worker process, so outbox events created by temporary demo activity await manual drain or scheduled reset rather than continuous background indexing. A trusted daily scheduler invokes the guarded reset command. It verifies demo mode, scheduler secret, fixed environment marker, dedicated database name/host, and responder role; deletes the dedicated demo workspace and temporary visitor records; reseeds canonical synthetic data and the accepted artifact; queues and drains semantic indexing; and verifies the journey. It exposes no button or HTTP reset endpoint and logs no secrets.

Configure the hosting provider's daily cron to run the backend image with:

```bash
python -m signalops.interfaces.remote_demo_reset
```

The scheduled job receives `SIGNALOPS_DEMO_RESET_AUTHORIZATION` from its private scheduler secret store; API and worker services do not need that invocation-only value. A repository checkout may use `make remote-demo-reset` with the same guarded environment. Run `make provision-demo` only for initial canonical provisioning.

Known limitations: this is a shared resettable account; unrelated frontend/API domains can encounter third-party-cookie policy; rate limiting is intentionally lightweight; provider free tiers may sleep or throttle; Qdrant is rebuildable rather than authoritative; and there has been no external security audit or formal load test.
