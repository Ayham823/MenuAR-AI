# Stage 07 local workspace architecture

[CR-010](https://github.com/Ayham823/MenuAR-AI/issues/165) activates the Research & AI Platform and Master Control Center. Their read-only browser shells share semantic HTML, CSS and browser modules in the existing FastAPI service. The frontend choice is provisional through Stage 16 and Gate 01. Playwright and axe are development dependencies.

```mermaid
flowchart LR
    research["Research and AI browser pages"] --> transport["Direct loopback preview policy"]
    control["Control Center browser pages"] --> transport
    transport --> selected["Fixed platform binding and page context"]
    selected --> canonical["Canonical authorization and scoped projections"]
    canonical --> store["Existing SQLite and artifact store"]
    canonical --> health["Local readiness checks"]
```

The route catalog and renderer specify the UI. The workspace adapter validates transport and maps the logical platform to a server-configured read grant. The existing service authenticates each read and applies purpose and scope. Browser responses are explicit projections with their own schemas. The REST bearer API and storage remain in the same service.

## Fixed local bindings

The preview starts disabled. An exact loopback origin and two distinct grants are required to enable it. The Research grant must have the `reader` role and `research/development` purpose. The Control grant must have the `reader` role and `control/administration` purpose. Startup validates both against the canonical store. Invalid bindings leave the browser workspace unavailable. Runtime role, identity, scope or revocation drift invalidates the affected binding until restart. The browser chooses a platform by its route. The server assigns the scope from that platform's fixed binding.

The server places one opaque, noncredential context in each authorized HTML page. Workspace requests send it in `X-Workspace-Context`. The server checks it against the current binding and revalidates the pinned canonical principal. The browser checks again before rendering received records and on focus or visibility changes. A rejected context clears old records and offers reload. The preview uses credential-free browser requests. Grants stay in the server, without browser account forms, cookies or token storage.

## Typed read API

Workspace operations are GET-only under `/api/v1/workspace`. [OpenAPI and operator runbook](../../../frontend/README.md)

| Route | Authorized projection |
| --- | --- |
| `/{platform}/context` | 204 for matching current context and principal. 409 for mismatched context. 503 for disabled or invalidated bindings. |
| `/{platform}/overview` | Up to six recent sessions owned by the bound identity within its exact scope. |
| `/{platform}/records/session/{record_id}` | Capture and processing status for an owned session. |
| `/control/records/{kind}/{record_id}` | Scoped model and configuration metadata, owned jobs and structural result status. |
| `/control/readiness` | Local database and artifact-store readiness using the existing service check. |

Invalid transport returns 403, unavailable records return 404, and invalid IDs or path enums return 422. JSON projections omit raw evidence, diagnostics, media URLs, credentials, and underlying scope and identity fields. Revision strings preserve SQLite integer precision. Existing canonical methods and grants retain their roles and scopes. Locked Test and historical restaurant scopes are never eligible for workspace bindings. The Stage 06 dataset and experiment records remain governed by their existing archive and purpose boundaries. Future browser projections need their own approved field allowlists.

## Transport and limitations

An opt-in preview requires numeric loopback ASGI peer and listener addresses, the configured listener port and scheme, and exact Host. If supplied, Origin must match. Browser fetch metadata rejects cross-site and cross-origin same-site requests. The supported direct launch disables proxy headers, and the workspace rejects forwarding headers. A proxy that replaces connection metadata and strips forwarding headers cannot be identified from the app. The preview therefore relies on direct socket metadata and trusts local processes with connection access. Production identity, TLS deployment, proxy trust, multi-user hosting and independent security review remain open.

The commercial browser and account implementation is preserved at [historical head `84df3b0f…`](https://github.com/Ayham823/MenuAR-AI/tree/84df3b0f6ac06332ee0d65ed4f5cfc7761796bd0). The governing plan preserves eight engines, 35 stages, seven gates, the T4/T5 research protocol and all archive obligations. GPT and Claude remain external manual tools. [CR-008](https://github.com/Ayham823/MenuAR-AI/issues/160)
