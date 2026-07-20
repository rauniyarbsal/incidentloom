# IncidentLoom API

FastAPI publishes the current contract at `/api/docs` and `/api/openapi.json`. The base path is `/api/v1`; JSON uses camelCase; IDs are UUIDs; list endpoints use bounded offset/limit pagination. Authentication uses short-lived bearer access tokens plus a rotated HTTP-only refresh cookie. Refresh/logout require CSRF protection. Incident mutation uses ETag/`If-Match`.

## Implemented endpoint groups

- Identity: `POST /auth/login`, `/auth/refresh`, `/auth/logout`; `GET /me` and `/protected`.
- Teams/services: `GET|POST /teams`; `GET|POST /services`; `GET|PATCH /services/{id}`.
- Incidents: `GET|POST /incidents`; `GET|PATCH /incidents/{id}`; `POST /incidents/{id}/transitions`.
- Investigation: `GET|POST /incidents/{id}/timeline`; `GET|POST /incidents/{id}/evidence`.
- Knowledge: `GET|POST /runbooks`; `GET|PATCH /runbooks/{id}`; `GET|POST /incidents/{id}/related`.
- Retrieval: `GET /search?mode=keyword|semantic` with type/service/incident/status filters and explicit keyword fallback disclosure.
- Async operations: `GET /operations/outbox`; `GET /operations/outbox/{id}`; `POST /operations/outbox/{id}/retry`.
- Semantic operations: `GET /operations/semantic-index`; `POST /operations/semantic-index/{type}/{id}/retry`.
- AI briefings: `POST /incidents/{id}/briefings`; `GET /ai/generations/{id}`; `GET /ai/generations/{id}/stream`; `POST /ai/generations/{id}/cancel`; `POST /ai/generations/{id}/accept`; `GET /incidents/{id}/artifacts`.
- Health: `GET /health/live`, `/health/ready`, and `/health/dependencies`.

Viewer roles can read authorized operational knowledge and completed briefings. Responders can manage incidents, investigation records, related links, and briefing requests/acceptance. Admins additionally manage teams, services, runbooks, outbox retries, and semantic projections. Every repository query is organization-scoped.

Errors use structured problem responses with a request ID. API keys, ingestion endpoints, audit storage, SSO, postmortems, external integrations, and autonomous actions are not implemented.
