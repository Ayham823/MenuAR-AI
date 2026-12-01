# Stage 07 design system and active routes

The Research & AI Platform and Master Control Center share the MenuAR AI design system. The header links directly to the other workspace. Each page identifies the current platform, and workspace data is read through the server's fixed scope for that platform.

## Tokens and components

| Foundation | Implementation |
| --- | --- |
| Color | Navy navigation, white surfaces, blue interaction, peach hero accent, and labelled semantic status tokens. |
| Typography | Local system fonts, fluid headings and readable line heights. |
| Layout | CSS Grid, common spacing and radius tokens, responsive sidebar, and logical properties for future localization. |
| Navigation | One main heading, semantic landmarks, skip link, current-page marker, keyboard focus and collapsible mobile menu. Escape closes the menu. |
| Data views | Scoped record lookup, recent-session list, readiness, and labelled loading, empty, failed and unavailable states. |
| Context recovery | Clears old records and offers reload after the server invalidates a page context. |
| Research lifecycle | Dataset and reference eligibility, RDLS, training and checkpoints, matched evaluation and model evolution have clearly labelled future read fields. |

The browser checks desktop, tablet and mobile reflow and right-to-left layout. English copy ships in this preview. Translation and physical-device and screen-reader verification remain open.

## Active routes

Paths in each row are relative to the stated root. Every active page requires the enabled direct loopback preview.

| Workspace | Root and routes | Read functions and research foundations |
| --- | --- | --- |
| Research & AI | `/ai`, `studio`, `evolution`, `compare`, `research`, `experiments`, `inspect`, `ar` | Owned research capture sessions, core T4/T5 research, future experiments and comparison. Reconstruction, interactive 3D and research AR remain unavailable. |
| Control, records | `/control`, `sessions`, `models`, `pipelines`, `configurations`, `capture-scale`, `quality`, `assets` | Owned capture sessions and jobs, scoped model and configuration metadata, and structural result status. |
| Control, research lifecycle | `datasets`, `rdls`, `training`, `experiments`, `evolution`, `compare` | Project-owned model development foundations, including dataset lineage, reference-aware targets, checkpoints, evaluation, version evidence, and reviewed release decisions. |
| Control, engineering | `infrastructure`, `monitoring`, `costs`, `docs`, `security`, `backup` | Actual local readiness, governing records and preservation status. Operational telemetry, cost readings and backup actions remain unavailable. |

Existing research studio session links and aliases `/control/project`, `/control/evidence`, `/control/versions`, and `/control/ar` remain available under the same gate. User-facing accounts, restaurant/commercial pages, public customer QR and publishing routes are deferred under [CR-010](https://github.com/Ayham823/MenuAR-AI/issues/165). Their historical code and screenshots remain available in the [earlier review tree](https://github.com/Ayham823/MenuAR-AI/tree/84df3b0f6ac06332ee0d65ed4f5cfc7761796bd0).

```mermaid
flowchart LR
    direct["Enabled direct loopback preview"] --> research["Research and AI"]
    direct --> control["Master Control Center"]
    research <-->|"Direct workspace links"| control
    research --> studio["Research capture, 3D and AR foundations"]
    control --> model["Datasets, RDLS, training and evaluation foundations"]
    control --> records["Scoped records and readiness"]
```

The research objective is a project-owned specialized food-to-3D model or integrated trained system. T4 FA-MONBV retains five gain objectives and one capture cost. T5 Learned Metric Scale requires independent dimensions and uncertainty. The browser does not run training or perform model promotion.

## Browser screenshots

Captured from the [disposable two-workspace fixture](../../../frontend/README.md). Visible capture labels are synthetic.

| View | Desktop · 1440 × 1000 | Mobile · 390 × 844 |
| --- | --- | --- |
| Research & AI | [Research Home](screenshots/research-desktop.png) | [Research Home](screenshots/research-mobile.png) |
| Master Control Center | [Project Overview](screenshots/control-desktop.png) | [Project Overview](screenshots/control-mobile.png) |
| Stale-context recovery | [Recovery view](screenshots/workspace-context-changed-desktop.png) | [Recovery view](screenshots/workspace-context-changed-mobile.png) |
