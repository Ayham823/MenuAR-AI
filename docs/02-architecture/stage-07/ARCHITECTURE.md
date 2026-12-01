# Stage 07 workspace architecture

## Provisional implementation decision

Render semantic HTML with the existing FastAPI service and use CSS plus browser ES modules for navigation, record reads and feedback. The rendering and route catalog are independent of persistence. The browser uses versioned read projections, and the projections call canonical application services. Playwright and axe are development-only dependencies. This is a replaceable Stage 07 implementation. Final frontend, model and architecture decisions remain at Stage 16 and Gate 01.

```mermaid
flowchart LR
    browser["Browser and shared components"] --> html["FastAPI workspace pages"]
    browser --> browserApi["Version 1 browser read API"]
    html --> workspacePolicy["Canonical grant and workspace policy"]
    browserApi --> workspacePolicy
    workspacePolicy --> projections["Scoped read projections"]
    projections --> backend["Stage 05 service and repositories"]
    backend --> sqlite["Existing SQLite metadata"]
    backend --> artifacts["Existing controlled artifact store"]
    browser --> health["Existing local readiness endpoint"]
    health --> sqlite
    health --> artifacts
```

- `frontend/catalog.py` declares audience, route and capability metadata. `frontend/views.py` composes semantic pages. Neither reads persistent records directly.
- `frontend/routes.py` applies server-side access and declares the typed HTTP boundary. `frontend/access.py` binds a browser session to the existing grant and rechecks it through the canonical service on every private read.
- `frontend/read_api.py` exposes explicit allowlisted projections. Recent sessions are bounded to six. Session and result views enforce session ownership, with the existing administrator exception only within the current scope. Job views also require the job owner or a scoped administrator. Model and configuration metadata are scope-wide within the authorized Control Center.
- Stage 06 RDLS and experiment storage retain their existing bindings and data purpose. Future browser readers require explicit scope and a reviewed projection for the permitted evidence. Stage 07 adds neither a parallel canonical database nor a route to raw research material.

## Browser API and error handling

All paths below share `/api/v1/workspace`. The existing `/openapi.json` defines patterns, enum values and discriminated response schemas. Existing Stage 05 endpoints and credentials remain available for their original uses.

| Method and path | Access and output |
| --- | --- |
| POST `/session` | Exact loopback host and same-origin JSON request. Accepts a platform, scope and development token. Verifies the canonical grant and returns the fixed workspace path with an opaque browser cookie. |
| DELETE `/session` | Exact host and origin. Discards the browser session and clears the cookie. |
| GET `/{platform}/overview` | Authorized audience and purpose. Returns `scoped_development` and up to six session summaries selected in the authenticated scope. |
| GET `/{platform}/records/{kind}/{record_id}` | Authorized audience, purpose and applicable ownership. All three audiences can read their allowed capture sessions. Only Control Center can look up models, configurations, jobs and structural result status. |
| GET `/health/ready` | Existing readiness endpoint outside the workspace prefix. Infrastructure and Monitoring use it to check the local database/store only. |

The client validates the versioned route, exact record identifier and kind, required fields and state vocabulary before rendering. Positive revisions are decimal strings to preserve SQLite 64-bit precision in JavaScript. The client renders values as text. Missing and foreign IDs use the canonical 404 behavior. Unauthorized audience/purpose returns 403, missing or expired access returns 401, malformed inputs return 422, and failed or invalid service responses show unavailable or retry states. No projection includes raw evidence, media bytes, artifact references, diagnostic paths, secrets or Locked Test records.

## Local access boundary and future decisions

Private sign-in is opt-in on a configured loopback origin. Its opaque process-local cookie is HttpOnly, SameSite Strict and time-limited. HTTPS cookies carry Secure when used with a local HTTPS endpoint. Canonical scope, role, audience, purpose and revocation are rechecked. Pages use no-store, a same-origin content policy and a no-referrer policy. The cookie is accepted only by the workspace routes. Restaurant identities and ordinary research identities cannot enter control routes, and Locked Test custody credentials are barred from the entire browser workspace.

Open decisions include production identity and tenant membership, multi-process session storage and TLS deployment, independent security and accessibility review, role-specific projection grants, localized copy, and evidence-backed live data integration. Master Control Center research views deliberately defer dataset browsing, external exports, training execution, candidate promotion, and rollback.

The eight engine contracts, three platform audiences, 35 stages, seven gates and research protocol remain governing. [CR-009](https://github.com/Ayham823/MenuAR-AI/issues/163) authorizes the foundation. [CR-008](https://github.com/Ayham823/MenuAR-AI/issues/160) permits only manual external GPT and Claude use. Archive custody, independent restoration acceptance, separate physical backup, academic review and scientific validation remain open.
