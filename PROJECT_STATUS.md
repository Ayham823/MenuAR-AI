# MenuAR AI — current status

Snapshot: 13 December 2026 (Asia/Jerusalem). Last accepted main: `40491e680ddcb0b5039bdeeeb26558e6b100f81f`, [PR #186](https://github.com/Ayham823/MenuAR-AI/pull/186). The consolidated engineering candidate awaits independent review and owner approval. Check live main, Issues, PRs and CI first. See [START_HERE](docs/handoff/START_HERE.md) and [NEXT_WORK](NEXT_WORK.md).

| Stage | Status | Evidence / boundary |
| --- | --- | --- |
| 01–09 | Provisionally registered foundation | Scope, environment, contracts, persistence, authored training/evidence, workspaces, security and integration. Formal independent obligations remain. |
| 10–12 | Research packages registered | Literature/gap, open-source assessment, model research; no final model selection. |
| 13 | Protocol registered | Capture, calibration, reference, rights, grouping and split design. |
| 14 | OPEN — dataset collection/qualification | [Stage 14 plan](docs/00-project/stage-14/README.md), [acceptance](docs/00-project/stage-14/GOVERNANCE-AND-HANDOFF.md), [Issue #180](https://github.com/Ayham823/MenuAR-AI/issues/180). |
| 15–16 | Not authorized to start | Development benchmarks and model/architecture selection; G01 after 16. |
| 17–23 | Future | Selected platform and E01–E05, G02 after 20, G03 after 23. |
| 24–30 | Future | Matched NBV baselines, T4/T5 training, decisions/stopping, supporting FAAR; G04 after 29. |
| 31–35 | Future | Final mesh, platform, physical AR, scientific evaluation, delivery; G05 after 33, G06 after 34, G07 after 35. |

Full individual stage order: [Master Backlog](docs/00-project/stage-01/01.06-MASTER-BACKLOG.md), [dependencies](docs/00-project/stage-01/01.07-DEPENDENCIES.md), [unified plan](docs/00-project/CR-007-UNIFIED-EXECUTION-PLAN.md). The old status columns are historical snapshots, not live task state.

## Evidence at accepted baseline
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

## Prototype integration candidate

- Integrates the original P01–P03 stack (#190–#193) and the #188 onboarding contribution. The authored checks exercise scoped engine receipts, comparator custody, incremental sparse reconstruction and private Research & AI review. [Integration claim](https://github.com/Ayham823/MenuAR-AI/issues/189#issuecomment-7678374018)
- The approved control-only WSL2 attempt stopped because the temporary user cgroup lacked `cpuset.cpus.effective`. Cleanup found no remaining probe units, transient files or cgroups. The attempt did not complete verification of memory, swap, isolation or the deadline. TripoSR execution and unreleased real-food operations remain blocked.

## Remaining obligations
CR-017 physical bidirectional exchange, independent archive/backup custody and witness, native Linux restore/relinking, branch protection verification, Windows patch eligibility and held-weight rights. Stage 14 independent references, data eligibility, group-disjoint splits, acceptance and explicit Stage 15 handoff. Commercial scope deferred under CR-010.

Team assignments and operational progress live in Issues/PRs. Do not interpret a snapshot as a task assignment. Refresh after accepted merges and decisions.
