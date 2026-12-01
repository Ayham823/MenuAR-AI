# Stage 07 verification report

**Submitted for technical and independent review**

Stage 07 started from GitHub main `7282042ccd0c00c3ff93a7cd6d9bd856e70f6ee5`. The live merge records confirmed PR #161 at `fd3690775f2566f4bb056196e9936c7c1d0c767a` and PR #162 at `7282042ccd0c00c3ff93a7cd6d9bd856e70f6ee5`. The owner authorized bounded Stage 07 entry. Independent human and scientific acceptance remain open. [CR-009](https://github.com/Ayham823/MenuAR-AI/issues/163)

## Governing evidence

The original Word references were read from registered main and verified by SHA-256 against the [scope baseline](../PROJECT_SCOPE.md). The architecture review also covered the [Stage 01 requirements](../stage-01/01.02-REQUIREMENTS.md), [Stage 04 architecture](../../02-architecture/stage-04/ARCHITECTURE.md), [platform routes](../../02-architecture/stage-04/PLATFORM-ROUTES.md) and [decisions](../../02-architecture/stage-04/DECISIONS.md), the [Stage 05 API](../../02-architecture/stage-05/API.md), the merged [Stage 06 foundation](../../06-training/stage-06/FOUNDATION.md) and the [CR-007 unified plan](../CR-007-UNIFIED-EXECUTION-PLAN.md). CR-008 governs external GPT and Claude use. [CR-008](https://github.com/Ayham823/MenuAR-AI/issues/160)

| Reference | SHA-256 |
| --- | --- |
| [Master](../references/MenuAR_AI_Master.docx) | `34215566d3b5accab3321c7e8d02dfb4c42bdfa8c6c2b62a15f267998c7262c0` |
| [WorkStages](../references/MenuAR_AI_WorkStages.docx) | `c061785c5ada249304fc12ff591794ee6176245c6356935a46cd3eca67ecd543` |

## Requirement coverage

| Baseline | Implemented and tested |
| --- | --- |
| WorkStages S07 and Master §§09–11 | Shared responsive tokens/components and navigable Research & AI, Restaurant and private Control Center foundations. Private routes are backed by canonical grants. |
| Stage 01 R-18, R-20–22 and the Stage 04 route map | Audience, exact tenant, role, scope and purpose enforcement before rendering or object access. Public customer and QR placeholders never resolve private data. |
| Stage 05 scoped API and evidence model | Typed reads for owned capture sessions, scoped models and configurations, jobs and staged structural result status. Local readiness uses the existing health endpoint. |
| CR-007, CR-008 and CR-009 | Stage 06 runs remain bounded and synthetic. The RDLS panel prepares future metadata for governed manual material. T4 FA-MONBV and T5 Learned Metric Scale remain core. The project-owned specialized model or integrated trained system remains the target. |

## Local verification

Windows ran Python 3.12.15, uv 0.13.0, Node 22.17.1, Chrome 158.0.8127.37, Playwright 1.65.1 and axe-core 4.14.1.

- The Python dependency lock, Ruff lint and formatting, Node source syntax checks and npm locked install passed. The 91 existing tests were preserved. All 103 Python tests passed in 24.389 seconds, including 12 new Stage 07 tests for routes, permissions, component markup, object isolation, revocation and API schemas.
- All seven browser checks passed in 10.731 seconds. They cover the three platform flows, live local reads, sign-in/logout, browser history, loading/empty/error/retry, readiness, keyboard navigation and viewport reflow. The viewport checks cover 320, 390, 820, 1024 and 1440 CSS pixels plus a right-to-left layout check. Automated axe checks found no violations in the enabled rule set across the three landing pages at desktop and mobile widths and the sign-in page.
- The capture run produced six screenshots, each visually inspected. The private screenshots use separately scoped, disposable synthetic records. [Screenshot index](../../02-architecture/stage-07/DESIGN-AND-ROUTES.md#browser-screenshots)

The full matrix runs on Windows Server 2025 and Ubuntu 24.04. It includes the preserved Stage 06 synthetic fixture, Python lock/lint/format/test checks and Stage 07 Chromium checks. Hosted results for the submitted commit are recorded on the PR.

## Targeted hardening

The initial PR review identified stale page context across shared-cookie changes and a gap between the configured origin and the actual transport peer. [Review of `3d84a30cc62ee9cc877e88cd6295865b41f2db1f`](https://github.com/Ayham823/MenuAR-AI/pull/164#issuecomment-7323162980)

- The page context now follows its authenticated session generation and canonical identity, scope and role. The server rejects missing, duplicate and wrong contexts, cancels authorization on grant drift, and checks for rotation after reading. Stale sign-out cannot invalidate the newly signed-in account. The context identifier is independent of the bearer token and the HttpOnly cookie secret.
- The browser clears old records after another tab switches tenants or signs out. A held response captured under the earlier account was delivered after a same-scope identity and role switch. The page's follow-up check rejected it before display. Two new screenshots show the recovery view. [Screenshot index](../../02-architecture/stage-07/DESIGN-AND-ROUTES.md#browser-screenshots)
- Loopback controls rejected a non-loopback peer with matching Host and Origin, a non-loopback server address and forwarded requests. Direct local sign-in and context checks succeeded, and the canonical bearer API continued to require and accept its own valid authorization. The supported launcher disables proxy address rewriting.
- Local Windows passed all **108 Python tests** and **10 browser checks**. The original 103 Python and seven browser tests were preserved and five Python and three browser regressions added. Python lock verification, Ruff lint and formatting, and Node syntax checks passed. The [Stage 07 PR](https://github.com/Ayham823/MenuAR-AI/pull/164) records Windows and Ubuntu CI for the hardening commit.

The preview relies on direct loopback ASGI socket metadata. A proxy that replaces the connection metadata and strips its forwarding headers cannot be independently identified by ASGI. The preview's supported launcher uses no such proxy. A grant change made outside the browser is detected on the next context check or scoped read.

## Limitations and acceptance

The preview uses an opt-in loopback origin, expiring process-local sessions and scoped read views. Production identity, TLS and session lifecycle, locale translations, physical-device and screen-reader verification, and independent security assessment remain open. Real reconstruction, metric-scale claims, 3D/AR export, restaurant publication and ordering, training controls, telemetry and costs require later work. Review eligibility, promotion and rollback still require recorded scientific and release evidence.

The eight engines, three platforms, 35 stages, seven gates and research protocol continue to govern the work. Stage 16 and Gate 01 retain final selection. Archive custody, independent restoration acceptance, a separate physical or off-host backup, rights and dataset eligibility, scientific review, and named independent acceptance remain open. Stage 07 is submitted for review and has no automatic Stage 08 entry.
