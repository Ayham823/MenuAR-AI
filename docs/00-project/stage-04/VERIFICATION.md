# Stage 04 verification report

**2026-12-01 · Provisional Architecture & AI Contracts · Prepared for review**

## Entry and evidence

[CR-003](https://github.com/Ayham823/MenuAR-AI/issues/150) authorizes limited Stage 04 entry after verified registration of [PR #149](https://github.com/Ayham823/MenuAR-AI/pull/149). GitHub reported the PR merged and live `main` at `d5bfca8ef2f434a8843f20caec4a0444a81b1ff0`. The isolated branch `feat/stage-04-provisional-contracts` starts at that commit. Prior owner authorization and AI-assisted reviews are recorded. Independent human and scientific review remains deferred.

| Governing input | Evidence and use |
| --- | --- |
| [Master](../references/MenuAR_AI_Master.docx) | sha256 `34215566d3b5accab3321c7e8d02dfb4c42bdfa8c6c2b62a15f267998c7262c0`. §§03–04 define engines and FA-MONBV. §§06–12 define data controls, the three platform surfaces and evidence. |
| [WorkStages](../references/MenuAR_AI_WorkStages.docx) | sha256 `c061785c5ada249304fc12ff591794ee6176245c6356935a46cd3eca67ecd543`. S04 defines outputs. S05 and S16 define the implementation and final decision boundaries. |
| [Stage 01 requirements](../stage-01/01.02-REQUIREMENTS.md) | Git blob sha256 `297b8639f9c3e99b0e14dd6cbcd64958b62763b0106365f1f01c1e05a24fb617`. The Windows checkout applies CRLF. The LF blob and Word inputs are byte-identical at the Stage 02 and Stage 03 merges. |
| [Stage 03 report](../stage-03/VERIFICATION.md) and [research matrices](../../01-research/stage-03/COMPARISON-MATRICES.md) | The package and its open questions were reviewed at the merged baseline. Feasibility and artifact-rights gaps remain open. Stage 04 creates a candidate-agnostic boundary. |

## Outputs and checks

| Output | Location and review point |
| --- | --- |
| System design and diagrams | [Architecture](../../02-architecture/stage-04/ARCHITECTURE.md) allocates eight engine responsibilities, dependencies, orchestration, extensibility, job lifecycle, evidence, research isolation and recovery. |
| Contract and adapter implementation | [Contract reference](../../02-architecture/stage-04/AI-CONTRACTS.md) links to in-process Python schema/version and payload contracts, named geometry/units, model registry, configuration pinning and the synthetic E01 adapter. |
| Interface maps | [Platform routes](../../02-architecture/stage-04/PLATFORM-ROUTES.md) maps each audience, shared services, QR grants, tenant isolation and the separately governed Locked Test boundary. Runtime authorization is still to be implemented and tested. |
| Decisions and limitations | [ADRs and open decisions](../../02-architecture/stage-04/DECISIONS.md) records requirement traceability, alternatives and evidence needed at later stages. |
| Synthetic verification | [Adapter tests](../../../tests/test_stage04_adapters.py), [geometry tests](../../../tests/test_stage04_geometry.py), and [evidence tests](../../../tests/test_stage04_evidence.py) exercise eight handoffs, replaceable registry bindings, competing depth conventions, explicit units/frame rejection, collecting and preview states, missing evidence, per-image revision integrity, FA-MONBV, export metadata and error propagation. |

Local Windows verification uses Python 3.12.14, uv 0.13.0, Ruff 0.15.0 and the locked PyTorch 2.15.0+cpu environment. The workspace cache permitted offline synchronization. A default sandbox cache permission error was resolved by pointing uv to that cache. The existing foundation workflow discovers all tests on Ubuntu 24.04 and Windows Server 2025 and attaches results to the reviewed commit.

At the initial PR head, local lock, lint and format checks and all 24 unit tests passed. PyTorch reported optional NumPy unavailable and continued. Documentation validation resolved 44 relative links and checked both diagram blocks and all eight engine labels. The diff was scoped to architecture docs, Python contracts and their synthetic tests and adjacent notes.

```text
uv lock --check --offline
uv run --locked --offline --no-sync ruff check .
uv run --locked --offline --no-sync ruff format --check .
uv run --locked --offline --no-sync python -m unittest discover -s tests -v
```

The fixtures use synthetic metadata and establish contract behavior. Model accuracy, physical AR verification, data custody, runtime authorization, storage durability and scientific acceptance require their own evidence.

## Targeted contract hardening

Review reproduced one-image preview, detached revision counts, verified metric results without supplied references, conflicting AR checks yielding true-scale evidence, and untyped nested references at the original [PR #151](https://github.com/Ayham823/MenuAR-AI/pull/151) head `0f1b8773a4a09c627d5d83aaa3136ce45e7ecc0b`.

| Finding | Regression evidence |
| --- | --- |
| Preview and revision consistency | Reject one-image or duplicate-image preview and mismatched revision counts. Demonstrate collecting with two views and preview with separate eligibility evidence. |
| Metric provenance | Reject unsupplied, retyped and digest-substituted physical refs. Require the same usable physical ref on the combined estimate and consistency evidence. Permit a learned-only estimate with its own provenance. |
| AR device validation | Reject duplicate and contradictory keys in results and approvals. Require an exact matching reviewed check with a separate review artifact. |
| Payload and adapter robustness | Reject untyped nested request/response and per-image evidence. Recheck reconstruction invariants on output. Classify invalid adapter output as nonretryable with protected diagnostic causes. |

Local Windows lock, lint and format checks passed. All 36 tests passed, including 12 new regression tests and the two baseline CPU smoke tests. The hardened draft keeps the configured preview sufficiency and quality criteria, device protocol and actual physical verification open. The checks apply to trusted Python contracts.

## Stage boundary and obligations

Final architecture and model choices remain scheduled for S16 and Gate 01. This branch adds no Stage 05 database/API, full UI, downloaded weights, training or Locked Test data access. Legacy artifacts remain preserved. Independent human and scientific review, archive custody, independent restore acceptance and a separate physical/off-host backup remain outstanding under [CR-001](https://github.com/Ayham823/MenuAR-AI/issues/146), [CR-002](https://github.com/Ayham823/MenuAR-AI/issues/148) and CR-003. Stage 04 is submitted for review and all seven gates remain in force.
