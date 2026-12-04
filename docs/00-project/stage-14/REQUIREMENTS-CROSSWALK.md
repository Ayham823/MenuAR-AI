# Stage 14 scientific and engineering crosswalk

The Master, WorkStages and registered requirements remain authoritative. Here each requirement maps to proposed Stage 14 evidence and a disposition for later verification. The Stage 13 hash records for both original Word files were rechecked against the verified source tree. [Master](../references/MenuAR_AI_Master.docx) · [WorkStages](../references/MenuAR_AI_WorkStages.docx) · [Registered requirements](../stage-01/01.02-REQUIREMENTS.md) · [Stage 13 traceability](../stage-13/TRACEABILITY.md)

## Project requirements

| Requirement | Required Stage 14 evidence and boundary |
| --- | --- |
| R-01 Food-to-3D | Source, camera, reconstruction-input, physical-reference and output evidence across dish groups. Integrated placement and export validation remain downstream. |
| R-02 Eight engines | Preserve E01–E08 and versioned ports. Enroll only in-scope evidence and track input/attribute/release linkage to the consuming engine. |
| R-03 Capture and segmentation | Accepted, rejected and repeated views, order, strata, calibration and independently adjudicated masks with taxonomy. |
| R-04 Variability and correction | Predeclared lighting/food/device blocks, original labels and changed-region reviews, uncertainty and correction lineage. |
| R-05 Camera and spatial | Intrinsics, frame/poses, depth semantics, masks/grids, coordinate conversion, registration checks and failed calibration receipts. |
| R-06 Incremental and final reconstruction | Paired candidate states from exact immutable prefixes. Qualified final and partial geometry references and held scoring sources. Later model execution retains the same correspondence rules. |
| R-07 Scale and dimensions | Independent, traceable axes, uncertainty, stage/measurement timing, volume closure, authority and fallback. |
| R-08 Quality and uncertainty | Scoped region eligibility, observed/inferred/unknown support, reference uncertainty and missingness, admissible confidence evidence. |
| R-09 Adaptive decisions | Fixed T4 gain support, signed gains, runtime-observable feasible candidates, effort/abstention and all failure denominators. |
| R-10 Final mesh, UV/PBR and export | Authored known assets, materials, scale, closure and appearance/mask evidence to support later qualification of final mesh and export. |
| R-11 True-scale AR | Qualified dimensions, pose/method and device strata remain planned prerequisites. Web 3D, Quick Look/USDZ, Android Scene Viewer, WebXR, placement, drift and fallback are subsequent evaluations. |
| R-12 Research contribution | Preserve causal T4 gain/cost evidence and T5 independent scale, alternatives and preregistered hypothesis support. |
| R-13 Candidate diligence | Retain Stage 10–12 candidates, rights and resource findings. Use Stage 14 metadata and qualification for evidence readiness. Stage 15 and 16 govern benchmarking and selection. |
| R-14 Governed dataset | Immutable, approved versions of separated real and synthetic groups with per-task quality, reproducible allocation and independent Locked Test. |
| R-15 T4/T5 training | Supply eligible pinned data, uncertainty and group-aware training target evidence. Model fitting, ablation and candidate selection require later authorization. |
| R-16 Fair experiments | H-01–H-05, matched observations, group-wise comparators, fixed budgets/settings, held data security and preregistered analyses retained. |
| R-17 Metrics | Specify scoped geometry, mask, pose, appearance, scale, volume, coverage, effort, abstention and uncertainty inputs. AR placement/fidelity and final resource results stay downstream. |
| R-18 Architecture | Reuse private scopes, canonical evidence, asset storage and local worker contracts. Review new code and real-data capabilities separately. |
| R-19 Resources and recovery | Bounded caps, RAM/VRAM, P50/P95, quotas, per-file validation, fault/restore receipts and independent witness. |
| R-20 Research platform | Preserve guided capture and per-image recovery, context, result and research lineage; use appropriate private scopes. |
| R-21 Control Center | Preserve restricted control views, audit/registry lineage and release approvals. Locked custody requires separate scoped privileges. |
| R-22 Protection | Source rights, consent, stage and purpose restrictions, isolated credentials and Locked Test, owner-controlled review, scans and CR-017 continuation. |
| R-23 Reproducibility | Code, lock, scope, seed/configuration, immutable manifests, dataset/split lineage, provenance, failure ledger, backup and audited restore. |
| R-24 Per-image evidence | Trace raw image and attempts through preprocessing, masks, calibration, depth, pose, revisions, independent references and validity, model/settings/weight pins, effort and any failure. |

## Hypothesis and evidence controls

| Hypothesis | Stage 14 support to qualify | Later comparison held to that design |
| --- | --- | --- |
| H-01 | Independent qualified geometry, fixed masks and eligible area, paired food groups and common view/attempt/time evidence | Adaptive versus declared comparator under common accepted-image budget, with paired dish geometry and secondary complete/attempt/time results |
| H-02 | Traceable per-axis length and uncertainty plus matched observation strata | Scale-head ablation using independent measured dimension MAE and separately recorded completion/volume outcomes |
| H-03 | Matched anchor/depth/pose and RGB strata, scale truth, uncertainty and failures | Scale/fusion versus feasible source-specific and learned baselines with comparable evidence, coverage-risk and failures |
| H-04 | Complete attempt/timing and insufficient-evidence ledger, scoped stop support and missingness | Noninferior evidence completion on an approved paired margin, then effort. Joint paired sample/censoring assumptions require review. |
| H-05 | Group-protected food and device holdouts, metadata and independent processing, report where estimates are underpowered | Food, device and joint shift with robust group-level uncertainty, no hidden test feedback, and exploratory labeling when appropriate |

The proposed qualification retains T4 FA-MONBV and T5 Learned Metric Scale as core contributions, RDLS as shared evidence and learning infrastructure, and FAAR as supporting. Maintain the five signed T4 gains plus nonnegative cost across fixed support, and keep independent truth, inference anchors and auxiliary pseudo-labels distinct. T1–T3 study and T6–T8 supporting work retain their existing roles. [Stage 13 targets](../../05-datasets/stage-13/TRAINING-TARGETS.md) · [Stage 13 statistical design](../../05-datasets/stage-13/SPLIT-AND-STATISTICS.md)

## Stages, gates and continuing obligations

The existing 35 stages and eight engines retain their identities. Stage 14 collects, qualifies and versions dataset evidence only after its own authorized decisions. Stage 15 benchmarks under separate authorization, Stage 16 selects under Gate 01. Preserve Gate 01 after S16, Gate 02 after S20, Gate 03 after S23, Gate 04 after S29, Gate 05 after S33, Gate 06 after S34 and Gate 07 after S35. This draft closes no scientific or engineering gate.

CR-008 manual external GPT/Claude and CR-010 active platform boundaries continue. Research & AI Platform and Master Control Center retain independent scopes. Restaurant and accounts remain deferred. All previous source, rights, operations and research evidence remains authoritative within its scope. CR-017 physical acceptance, archive/custody, security and weights obligations remain open. [Prior approved changes](../stage-13/TRACEABILITY.md#approved-changes-consulted) · [CR-017 verification](../cr-017/VERIFICATION.md) · [CR-018 authorization](https://github.com/Ayham823/MenuAR-AI/issues/180)
