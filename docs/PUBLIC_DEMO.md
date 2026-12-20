# Restricted public demo

IncidentLoom's public workspace is a portfolio reference implementation, not a production incident system.

> IncidentLoom is a portfolio reference implementation using synthetic data. Do not enter confidential, proprietary, credential, or production incident information.

There is no public signup, organization onboarding, or organization creation. The only shared identity is `demo@incidentloom.app`; its password is a backend deployment secret and its role is always `responder`. Showing the email on the login page is an explicit frontend option; the password is never a public variable.

The responder can sign in/out, view overview/incidents/services/published runbooks/evidence/timeline/related incidents/accepted AI artifacts, use keyword and semantic retrieval, create temporary synthetic incidents, add synthetic notes/decisions/evidence, and perform responder lifecycle transitions.

The responder cannot access Operations or semantic-index pages/APIs, retry outbox work, rebuild indexes, administer runbooks, users, memberships, roles, organizations, keys, or configuration, run resets, view secrets, or become admin. The navigation omits admin links, admin pages redirect, and backend application services remain the authoritative enforcement boundary.

The canonical incident includes one accepted, cited, synthetic briefing. It remains visible as a human-accepted artifact. Semantic retrieval uses native Gemini embeddings (`gemini-embedding-2`, 768 dimensions) over Qdrant. Live LLM briefing generation is enabled in the public demo (`SIGNALOPS_DEMO_ALLOW_AI_GENERATION=true` and `NEXT_PUBLIC_DEMO_ALLOW_AI_GENERATION=true`) using Groq (`openai/gpt-oss-20b`, provenance-aware `incident-briefing-v2` prompt) behind per-principal and provider Redis quotas, PostgreSQL single-active-generation concurrency guards, strict schema and citation validation, and backend-only provider keys. Generated drafts are read-only and require explicit human acceptance.

The single-service public demo deployment runs the opt-in in-process outbox worker (`SIGNALOPS_IN_PROCESS_WORKER_ENABLED=true`) inside FastAPI lifespan to process indexing and queued briefing events while the web instance is awake; polling pauses while the free-tier instance sleeps and resumes pending work or expired leases after restart under at-least-once semantics. Separately, a trusted daily scheduler command (`remote_demo_reset`) supports resetting demo state when scheduled. It verifies demo mode, scheduler secret, fixed environment marker, dedicated database name/host, and responder role; deletes the dedicated demo workspace and temporary visitor records; reseeds canonical synthetic data and the accepted artifact; queues and drains semantic indexing; and verifies the journey. It exposes no button or HTTP reset endpoint and logs no secrets.

Configure the hosting provider's daily cron to run the backend image with:

```bash
python -m signalops.interfaces.remote_demo_reset
```

The scheduled job receives `SIGNALOPS_DEMO_RESET_AUTHORIZATION` from its private scheduler secret store; API and worker services do not need that invocation-only value. A repository checkout may use `make remote-demo-reset` with the same guarded environment. Run `make provision-demo` only for initial canonical provisioning.

Known limitations: this is a shared demo account; unrelated frontend/API domains can encounter third-party-cookie policy; rate limiting is intentionally lightweight; free-tier web instances pause in-process worker polling while asleep and provider free tiers may throttle; Qdrant is rebuildable rather than authoritative; generated drafts are read-only without edit-before-accept and unaccepted drafts are only tracked within the active browser session across page reloads; LLM outputs remain probabilistic and require human verification despite schema and citation checks; and there has been no external security audit or formal load test.
