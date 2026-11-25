# Execution and evidence audit

Baseline on November 25, 2026, before the food cohort and website revision. The project owner identified `MenuAR_AI_1.docx` as the approved reference. Its SHA-256 is `23e83e452b3809fe6240ebcd1d827b86a211ca97911c1e7a388cdb14ed7cf71a`. The document has 37 sections. The [original roadmap](WORK_PLAN_AR.md) and [task index](TASK_INDEX_AR.md) preserve the 26 work packages and 125 task identities. The 13 AI versions represent product/research capabilities, so one software work package can support several versions.

## Evidence at the starting revision

| Area | Verifiable state | What would advance it |
|---|---|---|
| Upload, generation, persistence | FastAPI accepts bounded PNG/JPEG. SQLite and a separate CPU worker preserve uploads and review status. The CPU TripoSR worker recorded checkpoint and output hashes. The private phone store had four successful jobs and 11 GLB/USDZ pairs counting variants. | Test the same licensed inputs across model versions, with elapsed time and all failed uploads retained. |
| Single-image reconstruction | Base TripoSR, normalized input, automatic U²-Net and assisted plate masks have development evidence. Increasing resolution from 48 to 64 raised triangles from 3,160 to 5,946. The plate stayed deformed. The interrupted 96 run has no verified result. | Inspect masks alongside geometry with matched camera settings on other dish categories. |
| Dataset | The manifest validator covers relative assets, hashes and object-level separation. Private photos cannot be distributed. | Establish authorized measured physical examples, held-out camera references and a frozen object split. Separate development-only photographs from a supervised food cohort. |
| Model/compute | CPU execution at resolution 48 evidenced. Ubuntu exposed 12 logical processors and 7,785 MiB RAM during the audit. CUDA unavailable. | Bind an alternative provider only after license and hardware feasibility and a real model run. No paid allocation is authorized. |
| Food research | Real decoder mechanics/resume and a synthetic sphere sampler pilot are recorded on the research branch. The 32.4% sphere result does not estimate food performance. | Establish supervised food data, matched seeds, equal budgets and per-dish comparisons. |
| Scale and materials | An input measurement changes USDZ extent; saved files measured 24.00 and 27.50 cm in a package test. Vertex colors exist, with visible artifacts. | Calibrated food dimensions, uncertainty, camera references, acquired PBR maps and GLB/USDZ appearance comparison. |
| Delivery and devices | QR, browser 3D, owner publication and Quick Look package paths exist. No reviewed record demonstrated a fresh upload placed on a table on both devices. | Two physical tests with measured drift/scale, peer review and a Hebrew report containing only observed outcomes. |
| Recovery | The initial repository documents code/archive reproduction. | Restore live-store snapshots into an isolated path, verify model/artifact hashes, and distinguish local recovery from off-device redundancy. |

See the [worker evidence](../evidence/TRIPOSR_WORKER_CPU.md), [scale check](../evidence/MEASURED_PLATE_SCALE.md), [device recording form](../templates/AI_AR_EVIDENCE.md) and [research branch](https://github.com/Ayham823/MenuAR-AI/tree/feat/faar-development-pilot).

## Work packages and version dependencies

| Roadmap work packages | Versions | Method and acceptance |
|---|---|---|
| 0 foundation, 1 environment, 2 GitHub, 3 scope, 4 licensing | All | Reproducible repository, independent review, lawful inputs and explicit compute budget. |
| 5 model selection, 6 inference, 7 gradients/resume | L1, L4, L9 | Pin a runnable baseline, benchmark alternatives separately, restore a real food training checkpoint. |
| 8 dataset, 9 preprocessing, 10 leakage, 11 rendering/cameras | L1–L3, L7–L10 | Object-grouped data, crop and mask provenance, held-out camera views, measured references. |
| 12 protocol, 13 fine-tuning, 14 sampling, 15 FAAR pilot, 16 training, 17 ablations | L9–L10 | Preregister the endpoint and compare standard and adaptive training under the same budget. L11 and L12 are conditional extensions after these prerequisites. |
| 18 backend, 19 queue/storage, 20 mesh and textures | L1–L8, L13 | Preserve stable jobs, verify version-specific outputs, test shape and material changes separately. |
| 21 frontend, 22 QR/AR, 23 integration, 24 locked test, 25 final delivery | All runnable levels and L13 | Per-run originals, real-device evidence, immutable releases, independent test and Hebrew presentation. |

## GitHub review state at baseline

15 remote branches and 14 open PRs. Each PR's head had a successful Foundation check and zero submitted reviews at the time of inspection. The table lists heads independently of the merge queue. Review parent revisions first, rerun their children after a base change and obtain the required independent review.

| PR | Head | Base | Actions |
|---|---|---|---|
| [#142](https://github.com/Ayham823/MenuAR-AI/pull/142) | `feat/unified-upload-preview` · `e61967e` | `feat/measured-plate-scale` | [success](https://github.com/Ayham823/MenuAR-AI/actions/runs/45642632970) |
| [#141](https://github.com/Ayham823/MenuAR-AI/pull/141) | `feat/measured-plate-scale` · `3f63287` | `feat/generated-quick-look` | [success](https://github.com/Ayham823/MenuAR-AI/actions/runs/44948854742) |
| [#140](https://github.com/Ayham823/MenuAR-AI/pull/140) | `feat/generated-quick-look` · `d0d1e3a` | `feat/project-showcase` | [success](https://github.com/Ayham823/MenuAR-AI/actions/runs/44946940745) |
| [#139](https://github.com/Ayham823/MenuAR-AI/pull/139) | `feat/project-showcase` · `10dae66` | `feat/project-control` | [success](https://github.com/Ayham823/MenuAR-AI/actions/runs/44945453029) |
| [#138](https://github.com/Ayham823/MenuAR-AI/pull/138) | `feat/project-control` · `b5a5955` | `feat/triposr-worker` | [success](https://github.com/Ayham823/MenuAR-AI/actions/runs/44895519178) |
| [#137](https://github.com/Ayham823/MenuAR-AI/pull/137) | `feat/triposr-worker` · `c27a839` | `feat/public-menu-qr` | [success](https://github.com/Ayham823/MenuAR-AI/actions/runs/44801564908) |
| [#136](https://github.com/Ayham823/MenuAR-AI/pull/136) | `feat/public-menu-qr` · `ed702eb` | `feat/dish-review-ownership` | [success](https://github.com/Ayham823/MenuAR-AI/actions/runs/44798974462) |
| [#135](https://github.com/Ayham823/MenuAR-AI/pull/135) | `feat/faar-development-pilot` · `13bf5d2` | `feat/research-phases-0-11` | [success](https://github.com/Ayham823/MenuAR-AI/actions/runs/44796727193) |
| [#134](https://github.com/Ayham823/MenuAR-AI/pull/134) | `docs/study-guide` · `59adadd` | `chore/g0-foundation` | [success](https://github.com/Ayham823/MenuAR-AI/actions/runs/44948192054) |
| [#133](https://github.com/Ayham823/MenuAR-AI/pull/133) | `feat/research-phases-0-11` · `a58ed96` | `feat/data-manifest-contract` | [success](https://github.com/Ayham823/MenuAR-AI/actions/runs/44792661092) |
| [#132](https://github.com/Ayham823/MenuAR-AI/pull/132) | `feat/dish-review-ownership` · `fcc9c6e` | `feat/mock-upload-pipeline` | [success](https://github.com/Ayham823/MenuAR-AI/actions/runs/44792649931) |
| [#131](https://github.com/Ayham823/MenuAR-AI/pull/131) | `feat/mock-upload-pipeline` · `2ed02e9` | `feat/data-manifest-contract` | [success](https://github.com/Ayham823/MenuAR-AI/actions/runs/44792643224) |
| [#130](https://github.com/Ayham823/MenuAR-AI/pull/130) | `feat/data-manifest-contract` · `47d033b` | `chore/g0-foundation` | [success](https://github.com/Ayham823/MenuAR-AI/actions/runs/44792637737) |
| [#127](https://github.com/Ayham823/MenuAR-AI/pull/127) | `chore/g0-foundation` · `8f9679c` | `main` | [success](https://github.com/Ayham823/MenuAR-AI/actions/runs/44792389891) |

## Audit of the 125 task records

Each issue was fetched individually, including labels, state and dependencies. At baseline all were open: 97 marked to do, 19 in progress, eight in review and one blocked. The following table is a dated snapshot. Follow an issue for subsequent changes. A task with a partial experiment or passing software test still requires the issue's full acceptance evidence and peer review. Task IDs and dependency edges were preserved.

| Issue | Task | Starting status | Prerequisites |
|---|---|---|---|
| [#2](https://github.com/Ayham823/MenuAR-AI/issues/2) | [G0-01] Document supervisor approval status and meeting topics | todo | — |
| [#3](https://github.com/Ayham823/MenuAR-AI/issues/3) | [G0-02] Define the MVP scope and deferred features | in-progress | G0-01 |
| [#4](https://github.com/Ayham823/MenuAR-AI/issues/4) | [G0-03] Define H1, H2 and the role of FAAR | in-progress | G0-02 |
| [#5](https://github.com/Ayham823/MenuAR-AI/issues/5) | [G0-04] Verify the independent repository and project baseline | in-progress | G0-02 |
| [#6](https://github.com/Ayham823/MenuAR-AI/issues/6) | [G0-05] Define branches, pull requests and main protection | in-progress | G0-04 |
| [#7](https://github.com/Ayham823/MenuAR-AI/issues/7) | [G0-06] Adopt adjacent documentation for source files | review | G0-04 |
| [#8](https://github.com/Ayham823/MenuAR-AI/issues/8) | [G0-07] Run the source documentation check in CI | review | G0-06 |
| [#9](https://github.com/Ayham823/MenuAR-AI/issues/9) | [G0-08] Record team skills and learning gaps | todo | G0-01 |
| [#10](https://github.com/Ayham823/MenuAR-AI/issues/10) | [G0-09] Assign workstream leads and peer reviewers | todo | G0-08 |
| [#11](https://github.com/Ayham823/MenuAR-AI/issues/11) | [G0-10] Link learning objectives to exercises and evidence | todo | G0-08 |
| [#12](https://github.com/Ayham823/MenuAR-AI/issues/12) | [G0-11] Set up GitHub Issues and the definition of done | review | G0-05 |
| [#13](https://github.com/Ayham823/MenuAR-AI/issues/13) | [G0-12] Inspect MetaFood3D access and license terms | blocked | G0-02 |
| [#14](https://github.com/Ayham823/MenuAR-AI/issues/14) | [G0-13] Check model, weight and dependency licenses | todo | G0-03 |
| [#15](https://github.com/Ayham823/MenuAR-AI/issues/15) | [G0-14] Record available hardware and assess GPU options | in-progress | — |
| [#16](https://github.com/Ayham823/MenuAR-AI/issues/16) | [G0-15] Estimate compute and storage costs and budget | todo | G0-14 |
| [#17](https://github.com/Ayham823/MenuAR-AI/issues/17) | [G0-16] Prepare reproducible Python, Node and Docker environments | in-progress | G0-04 |
| [#18](https://github.com/Ayham823/MenuAR-AI/issues/18) | [G0-17] Establish risk, decision and evidence logs | in-progress | G0-02 |
| [#19](https://github.com/Ayham823/MenuAR-AI/issues/19) | [G0-18] Review G0 with the supervisor and record the outcome | todo | G0-01, G0-08, G0-12, G0-14 |
| [#20](https://github.com/Ayham823/MenuAR-AI/issues/20) | [G1-01] Select a licensed feasibility data sample | todo | G0-12 |
| [#21](https://github.com/Ayham823/MenuAR-AI/issues/21) | [G1-02] Inspect mesh, texture and camera files | todo | G1-01 |
| [#22](https://github.com/Ayham823/MenuAR-AI/issues/22) | [G1-03] Run Pixal3D inference and measure resources | todo | G0-13, G0-14 |
| [#23](https://github.com/Ayham823/MenuAR-AI/issues/23) | [G1-04] Pin the Pixal3D branch, commit and weights | todo | G1-03 |
| [#24](https://github.com/Ayham823/MenuAR-AI/issues/24) | [G1-05] Run InstantMesh inference and measure resources | todo | G0-13, G0-14 |
| [#25](https://github.com/Ayham823/MenuAR-AI/issues/25) | [G1-06] Verify input and camera compatibility | todo | G1-02, G1-03 |
| [#26](https://github.com/Ayham823/MenuAR-AI/issues/26) | [G1-07] Identify a trainable stage or adapter | todo | G1-03, G1-04 |
| [#27](https://github.com/Ayham823/MenuAR-AI/issues/27) | [G1-08] Verify forward and backward passes on a real model | todo | G1-01, G1-07 |
| [#28](https://github.com/Ayham823/MenuAR-AI/issues/28) | [G1-09] Verify parameter changes after an optimizer step | todo | G1-08 |
| [#29](https://github.com/Ayham823/MenuAR-AI/issues/29) | [G1-10] Save a checkpoint and resume training | todo | G1-09 |
| [#30](https://github.com/Ayham823/MenuAR-AI/issues/30) | [G1-11] Measure memory and time for a training step | todo | G1-09 |
| [#31](https://github.com/Ayham823/MenuAR-AI/issues/31) | [G1-12] Inspect mesh, texture and GLB quality | todo | G1-03 |
| [#32](https://github.com/Ayham823/MenuAR-AI/issues/32) | [G1-13] Compare candidate models in a decision record | review | G1-05, G1-10, G1-11 |
| [#33](https://github.com/Ayham823/MenuAR-AI/issues/33) | [G1-14] Define a fallback if feasibility fails | todo | G1-13 |
| [#34](https://github.com/Ayham823/MenuAR-AI/issues/34) | [G1-15] Review G1 evidence and record the gate decision | todo | G1-02, G1-10, G1-13 |
| [#35](https://github.com/Ayham823/MenuAR-AI/issues/35) | [G2-01] Decide whether reconstruction includes the plate | todo | G1-02 |
| [#36](https://github.com/Ayham823/MenuAR-AI/issues/36) | [G2-02] Select the model and trainable stage | todo | G1-15 |
| [#37](https://github.com/Ayham823/MenuAR-AI/issues/37) | [G2-03] Define a separate development pilot | todo | G1-02 |
| [#38](https://github.com/Ayham823/MenuAR-AI/issues/38) | [G2-04] Define data identities, hashes and provenance | in-progress | G1-02 |
| [#39](https://github.com/Ayham823/MenuAR-AI/issues/39) | [G2-05] Split the dataset by dish or object identity | in-progress | G2-04 |
| [#40](https://github.com/Ayham823/MenuAR-AI/issues/40) | [G2-06] Audit duplicates and split leakage | in-progress | G2-05 |
| [#41](https://github.com/Ayham823/MenuAR-AI/issues/41) | [G2-07] Define difficulty scoring using training data only | todo | G2-05 |
| [#42](https://github.com/Ayham823/MenuAR-AI/issues/42) | [G2-08] Define rendering cameras, masks and alignment | todo | G2-01, G2-05 |
| [#43](https://github.com/Ayham823/MenuAR-AI/issues/43) | [G2-09] Validate LPIPS as a primary metric candidate | in-progress | G2-08 |
| [#44](https://github.com/Ayham823/MenuAR-AI/issues/44) | [G2-10] Define supplemental and geometry metrics | todo | G2-08 |
| [#45](https://github.com/Ayham823/MenuAR-AI/issues/45) | [G2-11] Fix H1, H2, E2 and the E3 ablation component | in-progress | G2-02, G2-09 |
| [#46](https://github.com/Ayham823/MenuAR-AI/issues/46) | [G2-12] Define seeds, failure policy and paired analysis | todo | G2-11 |
| [#47](https://github.com/Ayham823/MenuAR-AI/issues/47) | [G2-13] Freeze the mock API contract and job states | review | G0-16 |
| [#48](https://github.com/Ayham823/MenuAR-AI/issues/48) | [G2-14] Verify the end-to-end mock workflow | review | G2-13 |
| [#49](https://github.com/Ayham823/MenuAR-AI/issues/49) | [G2-15] Record the algorithm decision and optional loss alternative | todo | G2-02, G2-11 |
| [#50](https://github.com/Ayham823/MenuAR-AI/issues/50) | [G2-16] Review G2 and freeze the data and protocol | todo | G2-05, G2-09, G2-11, G2-15 |
| [#51](https://github.com/Ayham823/MenuAR-AI/issues/51) | [G3-01] Implement a reproducible data loader | todo | G2-04, G2-05 |
| [#52](https://github.com/Ayham823/MenuAR-AI/issues/52) | [G3-02] Run the standard fine-tuning pilot E1 | in-progress | G2-02, G3-01 |
| [#53](https://github.com/Ayham823/MenuAR-AI/issues/53) | [G3-03] Compute difficulty features from training data | todo | G2-07, G3-01 |
| [#54](https://github.com/Ayham823/MenuAR-AI/issues/54) | [G3-04] Implement difficulty and category balanced sampling | review | G3-01, G3-03 |
| [#55](https://github.com/Ayham823/MenuAR-AI/issues/55) | [G3-05] Smooth and update difficulty scores | todo | G3-04 |
| [#56](https://github.com/Ayham823/MenuAR-AI/issues/56) | [G3-06] Test category balance and rare-category behavior | todo | G3-04 |
| [#57](https://github.com/Ayham823/MenuAR-AI/issues/57) | [G3-07] Run the FAAR fine-tuning pilot | in-progress | G3-02, G3-05 |
| [#58](https://github.com/Ayham823/MenuAR-AI/issues/58) | [G3-08] Match the training budget for E1 and E1-F | todo | G3-02, G3-07 |
| [#59](https://github.com/Ayham823/MenuAR-AI/issues/59) | [G3-09] Evaluate both pilots on development data | todo | G3-07, G2-09 |
| [#60](https://github.com/Ayham823/MenuAR-AI/issues/60) | [G3-10] Check training stability, crashes and NaNs | todo | G3-07 |
| [#61](https://github.com/Ayham823/MenuAR-AI/issues/61) | [G3-11] Choose one component for the E3 ablation | todo | G3-05, G3-06 |
| [#62](https://github.com/Ayham823/MenuAR-AI/issues/62) | [G3-12] Estimate the full training budget | todo | G3-08, G3-10 |
| [#63](https://github.com/Ayham823/MenuAR-AI/issues/63) | [G3-13] Pin configuration, seeds and dataset hashes | todo | G3-09 |
| [#64](https://github.com/Ayham823/MenuAR-AI/issues/64) | [G3-14] Resolve remaining camera and LPIPS issues | todo | G3-09 |
| [#65](https://github.com/Ayham823/MenuAR-AI/issues/65) | [G3-15] Decide whether to start full training | todo | G3-12, G3-13, G3-14 |
| [#66](https://github.com/Ayham823/MenuAR-AI/issues/66) | [G3-16] Review the two pilot runs and close G3 | todo | G3-02, G3-07, G3-15 |
| [#67](https://github.com/Ayham823/MenuAR-AI/issues/67) | [G4-01] Build the image upload interface and error handling | todo | G2-13 |
| [#68](https://github.com/Ayham823/MenuAR-AI/issues/68) | [G4-02] Build the upload API and validate files and limits | todo | G2-13 |
| [#69](https://github.com/Ayham823/MenuAR-AI/issues/69) | [G4-03] Create jobs and track their states | todo | G4-02 |
| [#70](https://github.com/Ayham823/MenuAR-AI/issues/70) | [G4-04] Run the worker outside the HTTP request | todo | G4-03 |
| [#71](https://github.com/Ayham823/MenuAR-AI/issues/71) | [G4-05] Store manifests and GLB assets with access controls | todo | G4-02 |
| [#72](https://github.com/Ayham823/MenuAR-AI/issues/72) | [G4-06] Design the database and implement migrations | in-progress | G2-13 |
| [#73](https://github.com/Ayham823/MenuAR-AI/issues/73) | [G4-07] Implement preprocessing and food masks | todo | G2-01, G3-01 |
| [#74](https://github.com/Ayham823/MenuAR-AI/issues/74) | [G4-08] Export meshes and textures to GLB | todo | G1-12 |
| [#75](https://github.com/Ayham823/MenuAR-AI/issues/75) | [G4-09] Validate GLB and enforce file size limits | todo | G4-08 |
| [#76](https://github.com/Ayham823/MenuAR-AI/issues/76) | [G4-10] Build a browser 3D viewer | todo | G4-08 |
| [#77](https://github.com/Ayham823/MenuAR-AI/issues/77) | [G4-11] Build the QR menu with approval before publication | in-progress | G4-06, G4-10 |
| [#78](https://github.com/Ayham823/MenuAR-AI/issues/78) | [G4-12] Test AR on an Android device | todo | G4-10 |
| [#79](https://github.com/Ayham823/MenuAR-AI/issues/79) | [G4-13] Test AR on an iPhone | in-progress | G4-10 |
| [#80](https://github.com/Ayham823/MenuAR-AI/issues/80) | [G4-14] Run full E1 training with pinned settings | todo | G3-16 |
| [#81](https://github.com/Ayham823/MenuAR-AI/issues/81) | [G4-15] Run full E1-F training under matched conditions | todo | G4-14, G3-16 |
| [#82](https://github.com/Ayham823/MenuAR-AI/issues/82) | [G4-16] Run the E3 ablation on development data | in-progress | G4-15, G3-11 |
| [#83](https://github.com/Ayham823/MenuAR-AI/issues/83) | [G4-17] Run the E2 preprocessing comparison | in-progress | G4-07, G4-14 |
| [#84](https://github.com/Ayham823/MenuAR-AI/issues/84) | [G4-18] Implement paired evaluation for E0, E1 and E1-F | todo | G2-09, G4-15 |
| [#85](https://github.com/Ayham823/MenuAR-AI/issues/85) | [G4-19] Implement experiment and run manifests | todo | G4-14 |
| [#86](https://github.com/Ayham823/MenuAR-AI/issues/86) | [G4-20] Verify the workflow from upload to viewing | todo | G4-04, G4-09, G4-10 |
| [#87](https://github.com/Ayham823/MenuAR-AI/issues/87) | [G4-21] Prepare a quality report for human review | todo | G4-18 |
| [#88](https://github.com/Ayham823/MenuAR-AI/issues/88) | [G4-22] Enforce ownership and asset access controls | review | G4-02, G4-05 |
| [#89](https://github.com/Ayham823/MenuAR-AI/issues/89) | [G4-23] Test the application with clearly marked mock outputs | todo | G4-20 |
| [#90](https://github.com/Ayham823/MenuAR-AI/issues/90) | [G4-24] Review G4 and independently reproduce a small run | todo | G4-15, G4-16, G4-20 |
| [#91](https://github.com/Ayham823/MenuAR-AI/issues/91) | [G5-01] Freeze checkpoints, configuration and renderer | todo | G4-24 |
| [#92](https://github.com/Ayham823/MenuAR-AI/issues/92) | [G5-02] Audit exposure to the locked test set | todo | G5-01 |
| [#93](https://github.com/Ayham823/MenuAR-AI/issues/93) | [G5-03] Run the locked test for the original E0 model | todo | G5-02 |
| [#94](https://github.com/Ayham823/MenuAR-AI/issues/94) | [G5-04] Run the locked test for standard fine-tuning E1 | todo | G5-02 |
| [#95](https://github.com/Ayham823/MenuAR-AI/issues/95) | [G5-05] Run the locked test for FAAR E1-F | todo | G5-02 |
| [#96](https://github.com/Ayham823/MenuAR-AI/issues/96) | [G5-06] Analyze H1 using paired comparisons by object | todo | G5-04, G5-05 |
| [#97](https://github.com/Ayham823/MenuAR-AI/issues/97) | [G5-07] Analyze H2 as the secondary comparison | todo | G5-03, G5-04 |
| [#98](https://github.com/Ayham823/MenuAR-AI/issues/98) | [G5-08] Summarize E3 and the isolated component effect | todo | G4-16, G5-06 |
| [#99](https://github.com/Ayham823/MenuAR-AI/issues/99) | [G5-09] Evaluate geometry when valid ground truth exists | todo | G5-02 |
| [#100](https://github.com/Ayham823/MenuAR-AI/issues/100) | [G5-10] Conduct blinded human evaluation using a rubric | todo | G5-03, G5-04, G5-05 |
| [#101](https://github.com/Ayham823/MenuAR-AI/issues/101) | [G5-11] Analyze failures and bias by food category | todo | G5-06 |
| [#102](https://github.com/Ayham823/MenuAR-AI/issues/102) | [G5-12] Measure runtime, VRAM, GLB size and device performance | todo | G4-13, G5-05 |
| [#103](https://github.com/Ayham823/MenuAR-AI/issues/103) | [G5-13] Complete Android and iOS AR verification | todo | G4-12, G4-13 |
| [#104](https://github.com/Ayham823/MenuAR-AI/issues/104) | [G5-14] Restore the checkpoint in a fresh environment | todo | G5-01 |
| [#105](https://github.com/Ayham823/MenuAR-AI/issues/105) | [G5-15] Audit licensing, privacy and secrets | todo | G5-01 |
| [#106](https://github.com/Ayham823/MenuAR-AI/issues/106) | [G5-16] Independently review results and calculations | todo | G5-06, G5-07, G5-11 |
| [#107](https://github.com/Ayham823/MenuAR-AI/issues/107) | [G5-17] Lock results and prevent tuning on test outcomes | todo | G5-16 |
| [#108](https://github.com/Ayham823/MenuAR-AI/issues/108) | [G5-18] Review G5 and document negative results | todo | G5-17, G5-13 |
| [#109](https://github.com/Ayham823/MenuAR-AI/issues/109) | [G6-01] Document the final architecture as implemented | todo | G4-24 |
| [#110](https://github.com/Ayham823/MenuAR-AI/issues/110) | [G6-02] Document FAAR and the limits of its contribution | todo | G4-16 |
| [#111](https://github.com/Ayham823/MenuAR-AI/issues/111) | [G6-03] Document the dataset, rights and splits | todo | G5-02 |
| [#112](https://github.com/Ayham823/MenuAR-AI/issues/112) | [G6-04] Write the experimental methodology and settings | todo | G5-01 |
| [#113](https://github.com/Ayham823/MenuAR-AI/issues/113) | [G6-05] Write the literature review with precise references | todo | G0-03 |
| [#114](https://github.com/Ayham823/MenuAR-AI/issues/114) | [G6-06] Write the abstract, problem and contribution | todo | G6-02 |
| [#115](https://github.com/Ayham823/MenuAR-AI/issues/115) | [G6-07] Report H1 and H2 results and statistical analysis | todo | G5-18 |
| [#116](https://github.com/Ayham823/MenuAR-AI/issues/116) | [G6-08] Report limitations and negative results | todo | G5-18 |
| [#117](https://github.com/Ayham823/MenuAR-AI/issues/117) | [G6-09] Write complete installation and operating instructions | todo | G4-24 |
| [#118](https://github.com/Ayham823/MenuAR-AI/issues/118) | [G6-10] Complete source documentation and CI audit | todo | G6-09 |
| [#119](https://github.com/Ayham823/MenuAR-AI/issues/119) | [G6-11] Package the experiment reproduction materials | todo | G5-14 |
| [#120](https://github.com/Ayham823/MenuAR-AI/issues/120) | [G6-12] Audit evidence links and hashes | todo | G6-07, G6-10 |
| [#121](https://github.com/Ayham823/MenuAR-AI/issues/121) | [G6-13] Prepare the full user workflow demo | todo | G5-13 |
| [#122](https://github.com/Ayham823/MenuAR-AI/issues/122) | [G6-14] Test network and processing failure recovery | todo | G4-20 |
| [#123](https://github.com/Ayham823/MenuAR-AI/issues/123) | [G6-15] Prepare the Hebrew presentation with original results | todo | G6-07 |
| [#124](https://github.com/Ayham823/MenuAR-AI/issues/124) | [G6-16] Conduct an independent handoff test | todo | G6-11, G6-13 |
| [#125](https://github.com/Ayham823/MenuAR-AI/issues/125) | [G6-17] Confirm submission requirements and deadline | todo | G6-08, G6-15 |
| [#126](https://github.com/Ayham823/MenuAR-AI/issues/126) | [G6-18] Review G6 and create a documented release | todo | G6-12, G6-16, G6-17 |
