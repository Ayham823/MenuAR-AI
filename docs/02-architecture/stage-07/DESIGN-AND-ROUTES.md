# Stage 07 design system and active routes

The Research & AI Platform and Master Control Center share the MenuAR AI design system. One menu serves both. Each page identifies its platform, and workspace data is read through the server's fixed scope for that platform.

## Tokens and components

| Foundation | Implementation |
| --- | --- |
| Color | Navy navigation, white surfaces, blue interaction, peach hero accent, and labelled semantic status tokens. |
| Typography | Local system fonts, fluid headings and readable line heights. |
| Layout | CSS Grid, common spacing and radius tokens, responsive sidebar, and logical properties for future localization. |
| Navigation | One menu with four groups, section tabs, breadcrumb, one main heading, semantic landmarks, skip link, current-page marker, keyboard focus and collapsible mobile menu. Escape closes the menu. |
| Lists and tables | Shared [components](../../../frontend/components.py.md): search, combined filters, order, pages kept in the address, and labelled blocks on a phone. |
| Data views | Scoped record lookup, recent-session list, readiness, and labelled loading, empty, failed and unavailable states. |
| Context recovery | Clears old records and offers reload after the server invalidates a page context. |
| Research lifecycle | Dataset and reference eligibility, RDLS, training and checkpoints, matched evaluation and model evolution have clearly labelled future read fields. |

The browser checks desktop, tablet and mobile reflow and right-to-left layout. English copy ships in this preview. Translation and physical-device and screen-reader verification remain open.

## Active routes

Every active page requires the enabled direct loopback preview. `/ai` pages use the Research grant and `/control` pages the Control grant, wherever the menu places them.

| Group | Section | Pages |
| --- | --- | --- |
| General | Overview | `/ai` |
| AI Workspace | AI Studio | `/ai/studio`, `/ai/studio/pair-check`, `/ai/generate/colmap-sparse-v1` |
| AI Workspace | AI Playground | `/ai/playground/runs` |
| AI Workspace | 3D & AR | `/ai/3d-ar`, `/ai/qr`, `/control/assets` |
| Research | AI Evolution | `/ai/evolution`, `/ai/compare` |
| Research | Experiments | `/control/experiments`, `training` |
| Research | Data Center | `/control/datasets`, `sessions`, `capture-scale`, `quality` |
| Research | Research | `/ai/research`, `/control/rdls`, `faar` |
| Engineering | AI Engines | `/control/engines`, `models`, `pipelines`, `configurations` |
| Engineering | Project Management | `/control`, `roadmap`, `costs`, `docs` |
| Engineering | Project Control | `/control/project-control`, `infrastructure`, `monitoring`, `security`, `backup` |

## Earlier addresses

`/ai/inspect` and `/ai/ar` open 3D & AR, `/ai/experiments` opens Research, `/control/project` and `/control/evidence` and `/control/ar` open the page that holds their content. `/control/evolution` and `/control/versions` redirect to `/ai/evolution`, and `/control/compare` to `/ai/compare`; a `#level-…` target is kept. User-facing accounts, restaurant/commercial pages, public customer QR and publishing routes are deferred under [CR-010](https://github.com/Ayham823/MenuAR-AI/issues/165). Their historical code and screenshots remain available in the [earlier review tree](https://github.com/Ayham823/MenuAR-AI/tree/84df3b0f6ac06332ee0d65ed4f5cfc7761796bd0).

The browser does not run training or perform model promotion.

## Browser screenshots

Captured from the [disposable two-workspace fixture](../../../frontend/README.md). Visible capture labels are synthetic.

| View | Desktop · 1440 × 1000 | Mobile · 390 × 844 |
| --- | --- | --- |
| Research & AI | [Overview](screenshots/research-desktop.png) | [Overview](screenshots/research-mobile.png) |
| Master Control Center | [Project Management](screenshots/control-desktop.png) | [Project Management](screenshots/control-mobile.png) |
| Stale-context recovery | [Recovery view](screenshots/workspace-context-changed-desktop.png) | [Recovery view](screenshots/workspace-context-changed-mobile.png) |
| AI Evolution | [AI Evolution](screenshots/evolution-desktop.png) | [AI Evolution](screenshots/evolution-mobile.png) |
| 3D & AR | [3D & AR](screenshots/library-desktop.png) | [3D & AR](screenshots/library-mobile.png) |
| AI Playground | [AI Playground](screenshots/playground-desktop.png) | [AI Playground](screenshots/playground-mobile.png) |
