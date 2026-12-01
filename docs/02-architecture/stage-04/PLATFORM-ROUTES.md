# Stage 04 platform routes and access boundaries

These names are proposed browser route templates. They allocate responsibilities under Master §§09–11 and Stage 01 R-18, R-20, R-21 and R-22. Authorization, endpoints, web pages and database schemas remain future work.

## Research & AI Platform

| Area | Proposed route | Responsibility and access |
| --- | --- | --- |
| Home | `/ai` | Public project overview and approved releases. Private links appear for eligible team members. |
| AI Studio | `/ai/studio`, `/ai/studio/sessions/{session}` | Research operator creates and recovers authorized sessions, guides capture, sees rejections, previews, dimensions, missing regions and confidence. Session membership controls reads/writes. |
| AI Evolution | `/ai/evolution/{level}` | Show approved release description and comparison. Eligible roles can generate with a pinned level. Prior results remain version-bound. |
| Compare | `/ai/compare/{comparison}` | Synchronized model/version comparisons on equivalent inputs and authorized evidence. Require access to every compared item. |
| Research | `/ai/research` | Public for approved summaries. Research team sees private protocol, evidence and adverse findings through authorized projections. |
| Experiments | `/ai/experiments/{experiment}` | Authorized researcher sees ordinary experiment status and evidence. Locked Test custody remains separate. |
| 3D Inspector | `/ai/inspect/{result}` | Interactive geometry, materials, dimensions and privileged evidence for eligible session/result readers. |
| AR Viewer and QR | `/ai/ar/{result}`, `/r/level/{release}`, `/r/result/{release}` | Approved GLB/glTF and USDZ releases with web 3D fallback. Distinct level and result QR grants resolve scoped, revocable release projections. Private evidence requires identity and explicit access. |

## Restaurant Platform · supporting

| Area | Proposed route | Responsibility and access |
| --- | --- | --- |
| Dashboard | `/restaurants/{tenant}` | Restaurant member with role and tenant membership sees its operational summary. |
| Menus and dishes | `/restaurants/{tenant}/menus`, `/restaurants/{tenant}/dishes/{dish}` | Tenant editors manage menus, dish information, prices and draft versions. |
| Capture | `/restaurants/{tenant}/dishes/{dish}/capture` | Tenant operator submits images and receives restaurant-scope guidance, preview and status. A shared worker runs under the tenant-scoped purpose with restaurant-owned artifacts only. |
| Review and publishing | `/restaurants/{tenant}/reviews/{release}`, `/restaurants/{tenant}/publications` | Separate review and publish capabilities. Approvals and publish/revoke actions are attributable. The reviewed version becomes an immutable customer projection. |
| Customer QR and AR | `/menu/{public-menu}`, `/menu/{public-menu}/ar/{published-dish}` | Public read of published menu entries and authorized AR/fallback assets. Customer grants cannot resolve team or internal draft references. |
| Orders | `/menu/{public-menu}/orders`, `/restaurants/{tenant}/orders` | Supporting customer checkout/status and separate tenant operator queue. Order data is scoped to customer receipt or tenant order roles, with distinct privacy and retention rules. |

## Master Control Center

All routes require a private team audience and explicit capability. The Control Center uses the same canonical records as approved Research & AI views and has no parallel database.

| Area | Proposed route | Responsibility and access |
| --- | --- | --- |
| Overview and progress | `/control`, `/control/project` | Team overview of stages, gates, priorities, notes and reviews. Include positive and negative evidence, and link actual GitHub records. |
| Models and pipelines | `/control/models`, `/control/pipelines` | Registry and versioned pipeline proposal. Maintainers preview and validate graph, model pins, rights and dependencies. Code changes follow GitHub review. |
| Configurations and capture/scale | `/control/configurations`, `/control/capture-scale` | Scoped editors propose and review capture, scale, quality and decision rules. Applied versions remain auditable and rollback points are explicit. |
| Datasets, training and experiments | `/control/datasets`, `/control/training`, `/control/experiments` | Separate capabilities for dataset curation, job control and experiment review. Locked data access or runs require separately recorded custody authorization. |
| Quality, evidence and documentation | `/control/quality`, `/control/evidence`, `/control/docs` | Authorized diagnostics, evidence links, reviewed reports, decisions and reproducibility records. Evidence links preserve data-purpose restrictions. |
| Versions, assets, 3D and AR | `/control/versions`, `/control/assets`, `/control/ar` | Release, asset and device-test review. Original and historical runs remain immutable. Public projections are reviewed before activation. |
| Infrastructure and costs | `/control/infrastructure`, `/control/costs` | Operators see queue, errors, CPU/GPU, memory, storage, restore and spending. Sensitive actions require capability and confirmation before dispatch. |
| Administration | `/control/admin` | Restricted membership, site policy, incident response and audited rollback. Secrets remain behind server-side infrastructure controls. |

## Shared services and enforcement design

- Authenticate by audience and purpose, then require capability and ownership or tenant membership for the exact object. Server-side policy applies on direct reads, mutations, queries, search, publication, artifact grants and job dispatch. Route prefixes and client navigation serve usability.
- Resolve tenant and scope from authenticated context, and verify them against the resolved object. Repository filtering scopes lists and lookups before records are returned. Artifact service issues short-lived, exact-object capabilities only after the same check. Deny by default and recheck on worker access, follow-up download and publication.
- Restaurant identity and customer grants have no private research, experiment, administrative or Locked Test capabilities, including catalog or list queries. A member with two appointments must choose an authorized audience per request. Team administrators need separate custody authority for Locked Test operations. Use independent credentials/storage policy and audited approvals for that boundary.
- Publication projects explicitly approved fields and immutable versioned asset references. Gallery, QR and public menus use separate grant types. Expiry, revocation and cache policies must protect previously private results. Never promote evidence or raw photo records through the public projection by default.
- Shared logical services include identity/policy, session/capture, worker orchestration, registry/configuration, versioned assets/evidence and release publication. Restaurant ordering remains within the commercial bounded context. Shared metadata does not imply shared access.

Later acceptance cases cover cross-tenant guessed IDs and query scope, direct artifact access, role drift, worker retry, revoked QR, private result projection, cost confirmation and unauthorized Locked Test dispatch. This is policy design and a review checklist. Future application enforcement must demonstrate those cases.
