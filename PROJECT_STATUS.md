# MenuAR AI — technical status and evidence

> **Continuous development within approved scope.** [Project Home #189](https://github.com/Ayham823/MenuAR-AI/issues/189) is the live authority for decisions and approvals; [NEXT_WORK](NEXT_WORK.md) holds the single execution queue. No data acquisition, weight use, real capture release, training, Locked Test, publication or stage transition without the applicable recorded release. Exact-head CI and owner approval precede merge.

## Product, 30 December 2026

The owner resumed the product work. It has a server, a restaurant and guest interface, four reconstruction engines and a geometry check that every model has to pass ([server](backend/product_server.py.md), [interface](docs/product-ui/README.md)). What is left is in order in [NEXT_WORK](NEXT_WORK.md#execution-queue), Q67 to Q79.

| Kind | What |
| --- | --- |
| Run on real food photos | One public burger, 90 frames, built by the server in 310 s and passed the check. The engine was tuned on that burger. In the benchmark 4 of 5 public burgers pass ([benchmark](evaluation/product/BENCHMARK.md)) |
| Run on drawn photos only | Real size from a printed card, camera positions from the sheet, E06 advice |
| Run in a container | A drawn dish built inside it, and its data survived a replaced container |
| Never done | A real phone, food the engine was not tuned on, a printed card with a ruler, a public address |

No stage, gate or scientific acceptance has moved.

## Current state, 27 December 2026

**The work is paused** since 27 December 2026 at the owner's request, with the finished work merged. [CR-019](docs/00-project/CR-019-PARALLEL-FRAMEWORK.md) holds the approved framework, [NEXT_WORK](NEXT_WORK.md) the 55 tasks, and [`configs/roadmap.json`](configs/roadmap.json) the state of every stage, gate and engine. Formal acceptance has not moved: S14 is the open stage, and no stage or gate is accepted yet. The last stable version is [`v0.1.0`](docs/handoff/VIEWER_AND_RELEASES.md#releases) of 24 December 2026. Main has moved on since then and contains:

| Area | State |
| --- | --- |
| Code | #247 to #264 and the next-photo benchmark are merged. Six CI jobs ran on main after each merge from #250 on |
| Levels | L01 to L23, L25 and L26, 27 records with failures included, in one [registry](scripts/registry.py.md). No ID changed |
| Engines | Six versions in [`configs/engines`](backend/engine_catalog.py.md), each pinned to a commit. The Playground, AI Evolution and Project Control read them from there. Nothing was added since v0.1.0. The newer methods `outline-hull-v1` (L22) and `box-cut-v3` (L25) run from the command line and are not Playground versions |
| Real food | One dish measured: surface v2 is 1.6 mm off in height (median) with selected photos and 6.1 mm with an earlier choice ([record](evaluation/real_food/DEPTH-REFERENCE.md)). With the selected photos, 52% of the whole food is present within 2 mm ([L23](evaluation/real_food/GEOMETRY-SCORE.md)). One run per photo set; size came from a depth image. The plate engine failed on that dish. Four public burgers are closed coloured models without real size: the outline overlap is 96% to 97% on photos that gave the model no shape or colour ([record](evaluation/real_food/BURGER-FROM-OUTLINES.md)). The food mask that needs no white plate is good on 38 of 60 plate photos and 36 of 36 clip frames ([L25](evaluation/real_food/FOOD-MASK-V3.md)). The owner's burger has no camera-based model yet |
| Unfinished | The comparison of four ways to choose the next photo (Q49). The runs on all four public burgers finished and their raw results are saved. They are not analysed, so there is no conclusion yet. The [tool](scripts/view_benchmark.py.md) is in main |
| Rights | [LICENSE](LICENSE): each of the three students keeps the rights to their own work and may work on the project. Another student's work is covered once that student agrees to the text. [Data rights](docs/05-datasets/DATA-RIGHTS.md) are listed by source |
| Data | Six private collections versioned with SHA-256 and uploaded to Drive on 24 December 2026, after the release. All 599 store files are there with matching checksums, and one file per collection was downloaded again and matched. The results of 25 December followed on 27 December: all 2,405 store files are there with matching checksums. `start.ps1 -Sync` restored all of it in a clean copy on the same computer; a second computer has not done it yet |
| Engineering plan | [DEV-00 to DEV-13 and D01 to D24](docs/handoff/DEVOPS_MASTER_PLAN_V1.md) |

Not verified: a second physical computer, and phone placement of the burger previews. Reviews before the merges were AI reviews; the owner waived the independent review for #250 and #256 only.

## Older snapshots

The rest of this page is a record of earlier states, kept as written.

Snapshot of 17 December 2026 (Asia/Jerusalem). The audited main baseline is
`1f0e777` through [#229](https://github.com/Ayham823/MenuAR-AI/pull/229).
Hosted CI did not run on that baseline: the [main run](https://github.com/Ayham823/MenuAR-AI/actions/runs/49912712534)
was blocked by GitHub billing before its first step. Ruff and 381 Python tests
(one skip) passed locally on Linux for the combined #230/#231 tree.
The Drive registry includes delivery 2026-12-16.1. Its archive and pinned files
were checked on a native Windows checkout, which restored and displayed the
L05 synthetic and L14 real-food sparse packages. The Windows viewer returned
the L14 GLB. Physical phone placement, measured scale and independent
second-computer acceptance remain open. Run `python -m scripts.resume` for the
live state and next task. See [START_HERE](docs/handoff/START_HERE.md) and
[NEXT_WORK](NEXT_WORK.md).

The stage table as it stood before CR-019:

| Stage | Status | Evidence / boundary |
| --- | --- | --- |
| 01–09 | Provisionally registered foundation | Scope, environment, contracts, persistence, authored training/evidence, workspaces, security and integration. Formal independent obligations remain. |
| 10–12 | Research packages registered | Literature/gap, open-source assessment, model research; no final model selection. |
| 13 | Protocol registered | Capture, calibration, reference, rights, grouping and split design. |
| 14 | OPEN — dataset collection/qualification; operational work paused | [Stage 14 plan](docs/00-project/stage-14/README.md), [acceptance](docs/00-project/stage-14/GOVERNANCE-AND-HANDOFF.md), [Issue #180](https://github.com/Ayham823/MenuAR-AI/issues/180). |
| 15–16 | Not authorized to start | Development benchmarks and model/architecture selection; G01 after 16. |
| 17–23 | Future | Selected platform and E01–E05, G02 after 20, G03 after 23. |
| 24–30 | Future | Matched NBV baselines, T4/T5 training, decisions/stopping, supporting FAAR; G04 after 29. |
| 31–35 | Future | Final mesh, platform, physical AR, scientific evaluation, delivery; G05 after 33, G06 after 34, G07 after 35. |

Full individual stage order: [Master Backlog](docs/00-project/stage-01/01.06-MASTER-BACKLOG.md), [dependencies](docs/00-project/stage-01/01.07-DEPENDENCIES.md), [unified plan](docs/00-project/CR-007-UNIFIED-EXECUTION-PLAN.md). The old status columns are historical snapshots, not live task state.

## Integrated result of 13 December 2026 — engineering only

Organization merge #196: `0c126dc20086738d030541a067d581ab95c96128`. Candidate #199 combines student work from #197 and #198; its exact-head CI [49165845391](https://github.com/Ayham823/MenuAR-AI/actions/runs/49165845391) succeeded, but no independent human review was recorded at this snapshot. It is not included in the accepted baseline. Refresh live GitHub before use. See the [results catalog](docs/handoff/RESULTS_CATALOG.md).

- Shared code and source baseline: [main](https://github.com/Ayham823/MenuAR-AI/tree/main) at `f62cd5b0315dc576fc500e2b383e22d2702eea88`, merged through [#195](https://github.com/Ayham823/MenuAR-AI/pull/195).
- Verified hosted [main CI](https://github.com/Ayham823/MenuAR-AI/actions/runs/49155649924): 291 Python tests and 16 browser checks per operating system, plus recovery and security checks. This is not a food accuracy measurement.
- Working: authored calibrated sparse reconstruction, incremental track growth, private research visualization and an initial next-view heuristic. Real-food reconstruction, dense food mesh, physical scale, trained food-specific models and verified AR remain unproven in the integrated prototype.
- Open contributor work: #187 needs corrections; #194 preserves negative authored results. Neither is merged. The organization PR does not change application code.
- Current operation state: limited resumption per #189; real data, model execution and training remain separately gated.

## Evidence from the preceding baseline
- [Hosted CI](https://github.com/Ayham823/MenuAR-AI/actions/runs/47547237806): Windows/Ubuntu passed locked checks, 272 Python and 15 Chromium checks per runner, security and authored recovery. This is engineering fixture evidence, not accuracy on real food.
- [Blender pilot](docs/05-datasets/stage-14/BLENDER-OPERATIONAL-EVIDENCE.md): 32 authored attempts completed; 24 disclosed, eight held. Budget exhausted; no new renders without approval.
- [Nutrition5k](docs/05-datasets/stage-14/NUTRITION5K-EXPLORATORY-RESULTS.md): six files, 1,639,098 bytes, three RGB/depth pairs; one ancestry-unresolved exploratory cohort. Missing depth 13.43–15.84%, above-cap 20.00–42.93%. No canonical dataset pins or verified metric projection.
- [Candidate batches](docs/05-datasets/stage-14/FOOD-DATASET-ACQUISITION-CANDIDATES.md): A NutritionVerse-3D, B SimpleFood45 remain held from media acquisition/admission. Other sources and rights are task-specific. No trained final model or scientific result established.

## Latest team evidence (reported, not independently rerun)
- [#177](https://github.com/Ayham823/MenuAR-AI/issues/177#issuecomment-7638352202): ShaDouJ-x3 reported 272/272 Python, 15/15 Chromium, 16 exchange checks included in Python, 211 restored files. Clean baseline; physical two-host test, persistent identity and independent human acceptance remain open.
- [#180](https://github.com/Ayham823/MenuAR-AI/issues/180#issuecomment-7657195771): metadata preflight A 18/18 paths/lengths; B 6/6 JPEG metadata and CSV pin. No media downloads. Group correspondence and Nutrition5k calibration unresolved.
- [Draft #187](https://github.com/Ayham823/MenuAR-AI/pull/187): ShaDouJ-x3 owns capture thumbnails and diagnostics. The contributor reported 6/7 original browser cases, and both CI jobs failed at the Stage 14 fixture step. Keep it separate until the original contributor reconciles it with the integrated baseline and corrects the known defects. [Contributor report](https://github.com/Ayham823/MenuAR-AI/pull/187#issuecomment-7657769987) · [CI](https://github.com/Ayham823/MenuAR-AI/actions/runs/48992775194)
- ShaDouJ-x3 reproduced the authored five-view P03 result on a second Windows host. Their separate draft #194 reported no successful registration for its six ranked candidate views and one successful registration among three controls. The authored demonstrations leave real-food performance and adaptive view selection unverified. [Second-host report](https://github.com/Ayham823/MenuAR-AI/issues/189#issuecomment-7677590045) · [Draft #194](https://github.com/Ayham823/MenuAR-AI/pull/194)
- Fifteen pre-baseline open PRs #127, #130–#143: preserve and classify against current scope; not automatically active/approved or mergeable. No automatic closure.

## Integrated engineering baseline

- The owner-directed engineering merge preserves the original P01–P03 stack (#190–#193) and #188 onboarding commits. The integration records technical review and exact-head verification. The authored checks cover scoped engine receipts, comparator custody, incremental sparse reconstruction and private Research & AI review. [Integrated head CI](https://github.com/Ayham823/MenuAR-AI/actions/runs/49151546421) · [Main CI](https://github.com/Ayham823/MenuAR-AI/actions/runs/49155649924)
- The approved WSL2 control-only attempt stopped at missing `cpuset.cpus.effective` and passed cleanup. A subsequent read-only check traced the missing controller to `user.slice`, which does not enable `cpuset` for child groups. The combined host controls remain unverified. TripoSR execution requires separate host, runtime, checkpoint and input releases.
- The separate [#194 study](https://github.com/Ayham823/MenuAR-AI/pull/194) recorded that none of six ranked authored views registered. A Windows replay reproduced this result. Its −18° attempt supplied 53 pose correspondences and still failed geometric consensus. Use this as negative authored evidence for registration-aware next-view work.

## Remaining obligations
CR-017 physical bidirectional exchange, independent archive/backup custody and witness, native Linux restore/relinking, branch protection verification, Windows patch eligibility and held-weight rights. Stage 14 independent references, data eligibility, group-disjoint splits, acceptance and explicit Stage 15 handoff. Commercial scope deferred under CR-010.

Team assignments and operational progress live in Issues/PRs. Do not interpret a snapshot as a task assignment. Refresh after accepted merges and decisions.

The local audit traced 61 of 228 references including 54 metadata reconstructions. 167 references and 94 additional mask targets remain open. The gallery shows local 3D variants by package ID. Second-device verification is pending.

### Local Playground

Six matched burger views produced zero registered models on the Windows CPU in sparse v1, surface v1 and surface v2. The recorded times were 24.625, 61.891 and 62.422 seconds respectively, including checkout and startup. These are individual failure timings. Burger AR remains pending. Windows starts through start.ps1. See scripts/playground_backup.py.md for private trial recovery.

## Local burger comparisons (#248)

[Windows observations and reproduction](docs/handoff/BURGER_CHECKS.md). Four camera-based paths returned no model on either input set. Two manual photo-profile previews exported successfully. They do not establish measured geometry, real scale, mobile placement or a new research level.
