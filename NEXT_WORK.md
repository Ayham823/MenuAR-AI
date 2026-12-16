# Pending work / العمل المتبقي

> **Continuous development within approved scope.** [Project Home #189](https://github.com/Ayham823/MenuAR-AI/issues/189) is the live authority for decisions and approvals. This file holds the **single execution queue**. Any agent on any authorized computer starts with `uv run --locked --no-sync python -m scripts.resume` (see [AGENTS](AGENTS.md#continue-work--أكمل-العمل)). No data acquisition, weight use, training, Locked Test, publication or stage transition without the applicable recorded release.

## Execution queue

Order is priority. States: Ready, In progress, Awaiting owner, Blocked, Held, Done. A task is claimed by an open PR or unmerged remote branch whose name or title contains its ID (for example `claude/q3-real-food-matching`, `[Q3] ...`); a branch already merged into main is not a claim. An In progress row with no active claim is partial work that any agent resumes in priority order, like a Ready row. `scripts.resume` reads this table from `origin/main` and those claims, and selects nothing while the checkout is unsynchronized, dirty or stale, or while GitHub, #189 or main CI is unknown or not green. Do not keep a second list elsewhere. Update the row in the same PR that changes its state.

| ID | Work | State | Depends on | Entry condition / evidence |
| --- | --- | --- | --- | --- |
| Q1 | Merge Drive recovery handoff #205 | Done | — | Merged `c3b7d6b`; exact-head CI 49392330088; independent cloud restore 64/64, database `6231e0a4…`, Blender 173/173 (2026-12-15). |
| Q2 | Unified resume workflow and agent instructions | Done | Q1 | Completed by PR #206 on its merge: `scripts.resume` (fail-closed selection, pinned Drive verify/restore with nonzero failure exit), `configs/drive-deliveries.json`, AGENTS/CLAUDE/Codex entry points. |
| Q3 | Real-food matching diagnosis: P03 matcher vs SIFT/ORB on identical approved pairs; overlap, EXIF, focal length, calibration and blur report | Awaiting owner | — | Needs owner-approved food photos with rights/custody, on the device that holds them or an approved private Drive folder; `scripts.compare_capture`. Record failures as evidence. Blocked 2026-12-15: no original approved food photos are in GitHub or Drive. Other eligible Ready items continue meanwhile. 2026-12-15: owner uploaded NU FOOD 360x10 (plastic replicas, CC BY-SA 4.0) to Drive; usable only as an auxiliary replica control via `scripts.compare_sequence`, not as real-food evidence. Replica sweep saved as level L10 (`evaluation/replica/nufood-360x10-matching.json`): at 30° steps SIFT/ORB support 3–24 of 120 pairs on low/mid rings, GrabCut masks do not help, cross-ring pairs ~0, top-down pairs mostly homography (little parallax). Real-food pairs and P03 (needs torch) still open. |
| Q4 | Second-device restore receipt for delivery 2026-12-14.1 | Ready | Q1 | `scripts.resume --drive-dir <folder> --restore-into <new folder>` on the physical second PC; post receipt to [#177](https://github.com/Ayham823/MenuAR-AI/issues/177). The 2026-12-15 cloud readback (64/64) is reported evidence only and does not satisfy this item. |
| Q5 | Experiment & Evolution Center: register each saved level/result with commit, lock, inputs, digests, command, metrics; view saved, reproduce, compare | In progress | Q2 | First slice: `evaluation/levels.json` (L01–L09, negative results kept), `scripts.levels` list/show/compare/reproduce in a pinned worktree, AI Evolution pages. Next: register new results from each merged PR and add input/output digests to receipts. |
| Q6 | Real-food sparse preview: registration, pose, reprojection and triangulation on a qualified session | Blocked | Q3 | Calibrated overlapping views with rights/custody release (see [capture request](https://github.com/Ayham823/MenuAR-AI/issues/189#issuecomment-7676868117)). |
| Q7 | Incremental MVP loop: request a useful extra view, accept/reject, update the same session and lineage, evidence-based stop/review | Blocked | Q6 | Existing pair-preview (2 views) and study (4–8 views) contracts. |
| Q8 | Research & AI and Master Control Center UX on both platforms | In progress | Q2 | Slice 1: `configs/roadmap.json` (35 stages, 7 gates, 8 engines, checked against the Master backlog) rendered in Control "Stages, Gates & Engines" and the overview; dark mode; AI Evolution ledger view. Slice 2: AI Studio capture session (every kept photo linked, matrix and groups, requested view, remove, save/open `menuar.capture-session.v1`) and interactive 3D inspector for sparse studies (orbit/zoom, colour by reprojection error or view count, cameras, extent box; scale unknown, no mesh). Next: mesh/material view when a reconstruction actually produces one; Control pages linked to engine evidence. |
| Q9 | Storage and sync: versioned immutable packages, readback, latest pointer only after verified restore, retention policy proposal | Blocked | Q4 | [#177](https://github.com/Ayham823/MenuAR-AI/issues/177); no live SQLite sync, no automatic deletion. Done ahead of Q4: dry-run `scripts.retention` (keep 3 newest verified backups plus all unique evidence; policy awaits owner approval). |
| Q10 | MVP v1.0 acceptance and private release | Blocked | Q7, Q8, Q9 | Real approved session, second-device run/restore, reproducible version and test receipts. |
| Q11 | Formal stages S14→S35 under their gates | Held | — | [#180](https://github.com/Ayham823/MenuAR-AI/issues/180), [Master backlog](docs/00-project/stage-01/01.06-MASTER-BACKLOG.md); MVP does not skip gates. |

TripoSR (P02) remains held for host, runtime, weight and input releases. Historical PRs #127 and #130–#143 are selective-reuse references, not queue items.

## Later work

Follow the original stage dependencies and gates for model benchmarking and selection, dense/high-fidelity reconstruction, learned capture and metric scale, controlled training, true-scale AR, independent evaluation and delivery. The old PRs are selective reuse references, not a parallel implementation backlog. See [historical inventory](docs/handoff/EXECUTION_HISTORY.md) and [formal roadmap](docs/00-project/stage-01/01.06-MASTER-BACKLOG.md).

<details>
<summary>Technical queue and prior recorded priorities (preserved; not active)</summary>

# Pending work — reference only

> **Development paused.** See [Project Home](https://github.com/Ayham823/MenuAR-AI/issues/189) for the live owner decision and readable status. This is a reference record only: do not claim, execute or merge work until the owner explicitly resumes development. Preserve existing work and all research scope.

Use current verified `main` in a separate checkout for each authorized student. The P01–P03 code baseline is the [#195 main merge](https://github.com/Ayham823/MenuAR-AI/commit/f62cd5b0315dc576fc500e2b383e22d2702eea88). Read live [Issues](https://github.com/Ayham823/MenuAR-AI/issues), [PRs](https://github.com/Ayham823/MenuAR-AI/pulls) and [PROJECT_STATUS](PROJECT_STATUS.md) before claiming work. The queue records priorities. Each operation requires its own applicable release.

| Priority | Work | Entry condition / source | Status / coordination |
| --- | --- | --- | --- |
| P0 | P03 private calibrated food reconstruction on Windows | Four to six overlapping views of one named portion, exact calibration and capture pins, rights, and an approved study packet | A textured bread roll and four views are proposed. Capture and release are pending. This work is independent of TripoSR host qualification. [Capture request](https://github.com/Ayham823/MenuAR-AI/issues/189#issuecomment-7676868117) |
| P0 | 14.01 / CR-017: complete team onboarding, named local identities, reviewer/custodian and approved two-host drill | [#177](https://github.com/Ayham823/MenuAR-AI/issues/177), [runbook](docs/00-project/cr-017/README.md) | Partial; ShaDouJ-x3 has reported local checks. Confirm independent roles, endpoints, transport before exchange. |
| P0 | 14.02: qualify exact source metadata and source-to-object linkage | [#180](https://github.com/Ayham823/MenuAR-AI/issues/180), [candidate list](docs/05-datasets/stage-14/FOOD-DATASET-ACQUISITION-CANDIDATES.md) | A/B metadata preflight already reported; do not repeat. Resolve individual delivery, rights, ancestry, correspondence and metric support. |
| P0 | 14.03: bounded intake qualification, Nutrition5k depth/calibration investigation | [intake](docs/05-datasets/stage-14/QUALIFIED-INTAKE.md), [exploratory evidence](docs/05-datasets/stage-14/NUTRITION5K-EXPLORATORY-RESULTS.md) | Existing adapters and authored tests; no real admission. No silent clamp or invented calibration. |
| P0 | A/B: exact permitted external acquisition | Candidate list and [release decisions](docs/00-project/stage-14/GOVERNANCE-AND-HANDOFF.md) | HOLD until exact scope, operations, rights, host/custody and approval. A 18 listed files 57,895,571 B; B 6 JPEG + CSV 11,730,902 B, private unmodified inspection only as cleared. No archive fallback. |
| P0 | 14.04–14.06: real reference pilot and independent review | [pilot](docs/05-datasets/stage-14/REAL-PILOT-AND-SCALING.md), [acceptance](docs/00-project/stage-14/GOVERNANCE-AND-HANDOFF.md) | Await owner/supervisor design and equipment approval. Existing Blender budget exhausted. |
| P1 | 14.07–14.09: scale by unmet task coverage, group splits, qualification and handoff | [partitions](docs/05-datasets/stage-14/COLLECTION-AND-PARTITIONS.md), [acceptance](docs/00-project/stage-14/GOVERNANCE-AND-HANDOFF.md) | Blocked by applicable preceding evidence/approvals. Locked Test requires separate release/custody. |
| P1 | Contributor prototype #187 | [Draft #187](https://github.com/Ayham823/MenuAR-AI/pull/187) | ShaDouJ-x3 will reconcile the branch with the integrated baseline and correct the known defects before renewed CI and review. |
| P1 | Registration-aware next-view selection | [Draft #194](https://github.com/Ayham823/MenuAR-AI/pull/194) | Keep the contributor’s diagnostic separate. Assess tracked 3D support and uncertainty before rewarding coverage. Measure registration success and paired error against fixed small-motion controls. |
| P1 | TripoSR host qualification | [P02 release request](https://github.com/Ayham823/MenuAR-AI/issues/189#issuecomment-7676013485) | Run separately from P03. Identify a host with enforceable CPU, memory, swap, deadline and isolation controls. Runtime, checkpoint and input releases are pending. |
| P2 | Historical PR triage | Open PRs #127, #130–#143 | Review reusable pieces later against current plan; no bulk merges or closures. |

Stage 15 benchmarking and Stage 16 selection follow accepted Stage 14 handoff. No model training or scientific claims authorized by this index. Use [collaboration workflow](docs/handoff/COLLABORATION_WORKFLOW.md) to claim a task with owner-confirmed scope and reviewer. Students may run non-overlapping permitted work in parallel.


</details>
