# Stage 05 verification report

**2026-12-01 · Database, API & Storage · Prepared for review**

[CR-004](https://github.com/Ayham823/MenuAR-AI/issues/152) authorizes limited Stage 05 entry. GitHub reported [PR #151](https://github.com/Ayham823/MenuAR-AI/pull/151) merged from hardened head `76a0cb4280efa5d65b13dfe9a5f97c2249a9f19f` into `cc89783a2feb47f357e8107ad77d8129c586c8ab`. The isolated branch starts from that merge. Owner acceptance and AI-assisted technical review are recorded. Independent human/scientific review remains open.

## Source trace and deliverables

| Input or output | Evidence |
| --- | --- |
| [Master](../references/MenuAR_AI_Master.docx) and [WorkStages](../references/MenuAR_AI_WorkStages.docx) | §§09–12 and Stage 05 define Python/FastAPI, SQLite, versioned data and guarded evidence. The Master and WorkStages SHA-256 digests remain `34215566d3b5accab3321c7e8d02dfb4c42bdfa8c6c2b62a15f267998c7262c0` and `c061785c5ada249304fc12ff591794ee6176245c6356935a46cd3eca67ecd543`. |
| [Stage 01 requirements](../stage-01/01.02-REQUIREMENTS.md) and [Stage 04 verification](../stage-04/VERIFICATION.md) | R-02, R-06, R-18–24 and the hardened Python shapes constrain persistence, boundaries and scope. Stage 04 architecture, contracts, routes and ADRs were used as the design baseline. |
| [Database and ER diagram](../../02-architecture/stage-05/DATABASE.md) | Eighteen tables and three checksum-pinned forward migrations. |
| [API](../../02-architecture/stage-05/API.md) | Scoped HTTP operations, eight Stage 04 wire schemas and OpenAPI and fault codes. |
| [Storage and access](../../02-architecture/stage-05/STORAGE-AND-ACCESS.md) | Verified private artifact read/write, owner checks, audience/custody enforcement and storage recovery. |
| [ADRs](../../02-architecture/stage-05/DECISIONS.md) | Stage 05 decisions, requirement trace and open items. |
| [Backend runbook](../../../backend/README.md) | Loopback startup, local synthetic grant setup and operator recovery. |

## Executed checks

Local Windows used Python 3.12.14, SQLite 3.53.1, uv 0.13.0, FastAPI 0.135.1, Pydantic 2.14.4 and the locked PyTorch 2.15.0+cpu baseline. The resolved environment also pins Starlette 1.10.0, Uvicorn 0.41.0, HTTPX 0.28.1 and Ruff 0.15.0. The initial PR head passed 59 tests, including all 36 existing tests and 23 Stage 05 tests.

- The migration suite exercised clean initialization, repeat execution, upgrade of a populated v1 schema, checksum rejection, incomplete migration rollback and cross-scope foreign-key failure.
- The HTTP suite exercised Stage 04 capture, assessment, revision and evidence round trips, malformed nested JSON and incompatible versions, duplicate/parallel retry, CAS revision conflicts, custody and tenant restrictions, and owner-write decisions.
- Storage tests observed a private staged file after simulated rename failure and a private orphan blob after simulated SQL failure. Reconciliation moved those files to quarantine, retained the committed test artifact and reported missing/corrupt committed data. Tests use temporary roots and generated synthetic data.
- The repository check resolved 51 relative links, verified both authoritative Word hashes and confirmed that the Stage 04 contracts and all existing tests are unchanged.

Starlette emitted a test transport deprecation notice for HTTPX. PyTorch emitted the existing optional NumPy warning. Both test paths completed. The offline cache initially lacked Linux metadata for re-resolving a changed direct pin. Refreshing the lock on the authorized package index resolved that, and the final lock check ran offline. The existing CI workflow discovers the complete suite on the published commit.

## Targeted hardening

The [review findings](https://github.com/Ayham823/MenuAR-AI/pull/153#issuecomment-7313138385) were reproduced at `145af99ab3639bcf30ac66c4eed02581d9b6b012`. A session could close with an accepted unapplied image and then reject its reconstruction. A same-scope unrelated artifact could be accepted as the result, and release metadata could be created without per-image evidence.

The hardening binds preview results to exact geometry IDs and digests, lets authorized research and control processing continue after capture closes, and preserves restaurant capture-only handling. Migration 003 stores immutable E02 anchors and retains earlier evidence as incomplete. New and recovered successful receipts must match the stored pose, intrinsics, frame and registered image. Release creation and retries require all accepted images through that result revision to have usable complete receipts. Structural evidence completeness leaves scientific validation and public publication under their existing review requirements.

Local lock check, Ruff lint and formatting passed on the hardened implementation. All 68 tests passed, preserving the original 59 test methods and adding nine regressions. The new tests exercised same-digest substitution, closed-session processing, restaurant capture-only status, pose/intrinsics mismatch, partial and missing receipts, storage-corrupt release retries, legacy anchors, database rollback and a populated v2-to-v3 upgrade.

## Acceptance boundary

Stage 05 remains open for independent review. Production authentication, actual worker dispatch, multi-host storage, power-loss durability and full release publishing require later evidence. No real Locked Test data was used. [CR-001](https://github.com/Ayham823/MenuAR-AI/issues/146), [CR-002](https://github.com/Ayham823/MenuAR-AI/issues/148), [CR-003](https://github.com/Ayham823/MenuAR-AI/issues/150) and CR-004 continue to govern scientific review, archive custody, independent restore acceptance and the separate physical/off-host backup. S16 and Gate 01 retain final model and architecture selection. Stage 06 remains outside this package.
