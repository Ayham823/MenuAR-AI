# Stage 07 verification report

**CR-010 revision submitted for review**

Stage 07 began from registered main `7282042ccd0c00c3ff93a7cd6d9bd856e70f6ee5` after PRs #161 and #162. CR-009 authorized the original Stage 07 foundation. The owner superseded the three-platform and account scope under CR-010 before registration. [CR-009](https://github.com/Ayham823/MenuAR-AI/issues/163) · [CR-010](https://github.com/Ayham823/MenuAR-AI/issues/165) · [Technical review](https://github.com/Ayham823/MenuAR-AI/pull/164#issuecomment-7323889486)

## Governing and preserved evidence

The [original Master and WorkStages hashes](../PROJECT_SCOPE.md), [Stage 01 requirements](../stage-01/01.02-REQUIREMENTS.md), [Stage 04 architecture](../../02-architecture/stage-04/ARCHITECTURE.md), [Stage 05 API](../../02-architecture/stage-05/API.md) and [Stage 06 foundation](../../06-training/stage-06/FOUNDATION.md) retain their historical provenance. The [governing execution crosswalk](../CR-007-UNIFIED-EXECUTION-PLAN.md) records CR-010 and its application to later integration. It retains the 35 stages, eight engines, seven gates and the scientific protocol. CR-008 keeps GPT and Claude as external manual tools. [CR-008](https://github.com/Ayham823/MenuAR-AI/issues/160)

The previous implementation, including restaurant and account code, original tests, screenshots and the transport hardening review, is preserved at [commit `84df3b0f6ac06332ee0d65ed4f5cfc7761796bd0`](https://github.com/Ayham823/MenuAR-AI/tree/84df3b0f6ac06332ee0d65ed4f5cfc7761796bd0). Its [verification report](https://github.com/Ayham823/MenuAR-AI/blob/84df3b0f6ac06332ee0d65ed4f5cfc7761796bd0/docs/00-project/stage-07/VERIFICATION.md) and [CI run](https://github.com/Ayham823/MenuAR-AI/actions/runs/46731884804) remain historical evidence. Restaurant screenshots were removed from the active screenshot set and remain available in that commit.

## Verification coverage

| Previous coverage | Current evidence under CR-010 |
| --- | --- |
| Stage 02 through 06 Python tests | All 91 tests remain as originally tracked. |
| Stage 07 route, component, projection and access tests | Active route inventory, semantic navigation, owned and bounded session lists, typed model/configuration/job/result projections, no raw evidence, and canonical bearer authorization. |
| Browser account lifecycle and cookie expiry | The preview denies access by default and on invalid grants. Both direct workspaces require separate fixed readers. No browser account endpoints, credential forms or issued cookies. Restart invalidates both old contexts. |
| Tenant and role switch tests | Real direct navigation with independent tab contexts, wrong-context and scope override denials, and revalidation after canonical role, identity, scope or revocation drift. Commercial and Locked Test grants cannot bind. |
| Delayed response and stale browser state | The server discards results when a binding is invalidated during a read. The browser clears a delayed response after failed context revalidation and removes previously rendered records after a binding becomes unavailable. |
| Loopback and isolation checks | Forged Host and Origin cannot admit a non-loopback peer or listener. Forwarding headers, wrong listener port and cross-origin requests fail. Canonical bearer reads remain protected and available independently. |
| Responsive and accessibility checks | Browser reflow, keyboard navigation, axe scans and recovery screenshots cover the two active surfaces. |

## Local results

Local Windows passed **108 Python tests** and **10 Chromium checks**, with zero browser skips when capture was enabled. The lock, Ruff lint and formatting, Node syntax and documentation link checks passed. The browser used the disposable synthetic fixture. Six screenshots at 1440 × 1000 and 390 × 844 cover both active landings and stale-context recovery. [Screenshot index](../../02-architecture/stage-07/DESIGN-AND-ROUTES.md#browser-screenshots)

The exact-head Windows Server 2025 and Ubuntu 24.04 workflow runs the pinned Python and browser packages, lint and formatting, the full suites, and the Stage 06 synthetic fixture. Hosted outcomes are recorded on [PR #164](https://github.com/Ayham823/MenuAR-AI/pull/164).

## Open acceptance and limitations

The priority is a project-owned specialized food-to-3D model or integrated trained system. RDLS, dataset lineage, training and checkpoints, evaluation and model evolution have navigable foundations. The preview reads authorized development records. Live training, camera reconstruction, model promotion, public release and physical AR remain later work. Final model and frontend selection remain at Stage 16 and Gate 01.

Direct loopback grants access to processes that can connect to the configured local port. Proxy and multi-user deployment, independent security and accessibility checks, scientific and academic review, archive custody, restore witness, a separate physical or off-host backup and independent acceptance remain open. Stage 08 requires separate entry authorization.
