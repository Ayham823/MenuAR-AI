# Stage 07 design system and route map

The Research & AI Platform, supporting Restaurant Platform and private Master Control Center share the MenuAR AI visual system. Each has its own workspace navigation and context label. Verified capabilities appear with the development records they can read. Future and unavailable views explain their prerequisite without presenting an executable action.

## Tokens and components

| Foundation | Implementation |
| --- | --- |
| Colors | Ink `#17263c`, canvas `#f4f6fa`, white panels, navy navigation, blue interactive accent, peach hero accent, semantic green and amber status tokens. Text labels accompany color for state and orientation. |
| Typography | System sans-serif. Fluid headings, readable line heights and visibly distinct labels. System fonts avoid a network dependency and allow platform glyph fallback. |
| Spacing and shape | CSS custom properties for recurring spacing, card radius and shadows. CSS Grid and logical margins/padding handle variable content widths. |
| Workspace shell | Named navigation, one primary heading, landmarks, skip link, current-page marker, focus indicators and keyboard-operated mobile menu. Escape closes the mobile navigation and returns focus. |
| Cards and actions | Hero only for landing views. Quick links identify their destination. Buttons execute supported actions, and links navigate. Unavailable actions appear as text. |
| Scoped list and lookup | Recent-session list, typed record lookup by ID, explicit loading, empty, error and retry states. Form fields carry labels and scope-aware hints. |
| Record and status | Read-only key/value output, status labels and clear separation between persisted development records, the disposable synthetic demo and future fields. Status updates use a live region. |
| Account change recovery | Clears the previous record view. Reload checks the current account against the page URL, and sign-in lets the user select a workspace explicitly. |

Desktop uses a persistent sidebar and two-column dashboard. Tablet narrows the sidebar and reflows shortcut cards. Mobile stacks the layout and adds a collapsible navigation menu. Layout checks cover 320, 390, 820, 1024 and 1440 CSS pixels. English is the only translation shipped. The renderer emits language and direction, uses reusable copy, and the layout is checked with a right-to-left direction. Translation review, locale-specific number/date formatting and assistive-device acceptance remain open.

## Route map

Paths in each row are relative to the stated root. Empty paths open the landing page. Only the research Home, Research and AI Evolution pages are public within the research workspace. Other research paths require an ordinary development grant. All tenant routes check the exact restaurant scope. Every control route requires an administration-purpose control grant.

| Platform | Root and routes | Working read functions |
| --- | --- | --- |
| Research & AI | `/ai`, `studio`, `evolution`, `compare`, `research`, `experiments`, `inspect`, `ar` | Private AI Studio lists authorized sessions and reads a capture record by ID. Research explains T4 FA-MONBV and T5 Learned Metric Scale. Releases, comparison, interactive geometry and AR are unavailable. |
| Restaurant, supporting | `/restaurants/{tenant}`, `menus`, `capture`, `reviews`, `publications`, `ar`, `orders` | Dashboard and Capture list tenant-owned development sessions and show capture-only status. Menu editing, review, publication, QR, customer 3D/AR and ordering are unavailable. |
| Control, workspace | `/control`, `sessions`, `models`, `pipelines`, `configurations` | Recent sessions, capture and processing status, registry version metadata, persisted job bindings and configuration revisions. |
| Control, research and evidence | `capture-scale`, `quality`, `datasets`, `rdls`, `training`, `experiments`, `evolution`, `compare`, `assets` | Capture records and structural result/evidence status. Dataset lineage, manual RDLS inputs, checkpoints, experiments, baseline comparisons, evaluation reports and reviewed version actions have explicit future read fields. |
| Control, operations | `infrastructure`, `monitoring`, `costs`, `docs`, `admin`, `backup` | Actual local store/database readiness and links to governing records. Security and Backup require an administrator. Security shows the active role. Operational telemetry, cost readings and backup actions are unavailable. |

Supported aliases are `/control/project`, `/control/evidence`, `/control/versions`, `/control/ar`, `/restaurants/{tenant}/dishes` and `/ai/studio/sessions/{session_id}`. Object detail routes beyond session lookup and the Stage 07 read API remain planned. The public routes `/menu/{id}`, `/menu/{id}/ar/{dish}`, `/menu/{id}/orders`, `/r/level/{release}` and `/r/result/{release}` show unavailable views independent of the supplied ID. They expose no release or object data. Future customer projection and separate level/result QR grants follow the [Stage 04 route map](../stage-04/PLATFORM-ROUTES.md).

```mermaid
flowchart LR
    publicHome["Public research Home"] --> research["Research and AI Evolution"]
    publicHome --> signIn["Workspace sign-in"]
    signIn --> studio["Research AI Studio"]
    signIn --> restaurant["Tenant dashboard and Capture"]
    signIn --> control["Control Center"]
    control --> reads["Scoped record lookup and local readiness"]
    control --> plans["Future learning and model review views"]
    customer["Public menu and QR paths"] --> unavailable["Unavailable customer or release view"]
```

The final objective is a project-owned specialized food reconstruction model or integrated trained model system. Future versions will tie dataset and configuration pins to training runs, checkpoint lineage, matched baselines, evaluations and review records. Promotion and rollback require later authorization and evidence.

## Browser screenshots

Captured from the implemented app using the [disposable fixture](../../../frontend/README.md). Research shows the public Home, and the two private workspaces show separate synthetic grants. No credential appears in the images.

| Platform | Desktop · 1440 × 1000 | Mobile · 390 × 844 |
| --- | --- | --- |
| Research & AI | [Research Home](screenshots/research-desktop.png) | [Research Home](screenshots/research-mobile.png) |
| Restaurant | [Restaurant Dashboard](screenshots/restaurant-desktop.png) | [Restaurant Dashboard](screenshots/restaurant-mobile.png) |
| Master Control Center | [Project Overview](screenshots/control-desktop.png) | [Project Overview](screenshots/control-mobile.png) |
| Workspace context changed | [Recovery view](screenshots/workspace-context-changed-desktop.png) | [Recovery view](screenshots/workspace-context-changed-mobile.png) |
