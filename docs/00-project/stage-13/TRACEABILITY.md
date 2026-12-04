# Stage 13 requirements and review record

The draft maps planned evidence to the registered R-01–R-24. The Master and WorkStages remain the sources of authority. All mappings are planning dispositions, not changed requirements or accepted outcomes.

| Reference | Verified SHA-256 |
| --- | --- |
| [MenuAR AI Master](../references/MenuAR_AI_Master.docx) | `34215566d3b5accab3321c7e8d02dfb4c42bdfa8c6c2b62a15f267998c7262c0` |
| [MenuAR AI WorkStages](../references/MenuAR_AI_WorkStages.docx) | `c061785c5ada249304fc12ff591794ee6176245c6356935a46cd3eca67ecd543` |

## Requirement dispositions

| Requirement | Planned evidence and later verification |
| --- | --- |
| R-01 Food-to-3D | Stable capture, qualified scale/geometry references and traceable exported evidence. Integrated operation and true-scale performance remain for later stages. |
| R-02 Eight engines | Preserve versioned ports and supporting shared services. Map measurements to current E01–E08 contracts and keep scope and dataset revisions. |
| R-03 Capture and segmentation | Multi-view sectors, modality, quality checks, rejected/retaken views and component mask plan. |
| R-04 Variability and correction | Sampling across lighting/backgrounds and versioned reviewer corrections, original evidence, uncertainty and reasons. |
| R-05 Camera and spatial | Named frames, calibrated intrinsics, poses, depth semantics, validity, change and registration checks. |
| R-06 Incremental and final reconstruction | Paired immutable before/after revisions and pre-preview handling. Validate separately supported final geometry later. |
| R-07 Scale and dimension | Independent dimension/volume protocol and T5 source eligibility, calibrated authority, estimates and fallback. |
| R-08 Quality and uncertainty | Per-region observed/inferred/unknown, masks and uncertainty, defect, disagreement and abstention plan. |
| R-09 Adaptive decisions | T4 gain/cost labeling, candidate and decision trace, predeclared actions and incomplete stop. |
| R-10 Final mesh, UV/PBR and export | Synthetic mesh, closure, metric units, appearance and artifact lineage. Real export and fidelity qualification remain later. |
| R-11 True-scale AR | Preserve metric evidence requirements and device generalization. Actual Web 3D, iOS Quick Look/USDZ, Android Scene Viewer, WebXR, placement/scale/drift and fallback remain later validations. |
| R-12 Research contribution | Causal five gains plus cost, independent references, literature alternatives, hypotheses and supervisor review. |
| R-13 Candidate diligence | Evidence-led dataset and rights screening alongside Stages 11–12 model candidates. S15 benchmarking and S16/Gate 01 decision retained. |
| R-14 Governed dataset | Real and Blender taxonomy, stable multiview collection plan, independent references and error, rights, versions and group splits. |
| R-15 T4/T5 training | Eligible supervised/feedback labels, uncertainty, provenance, seed/config/checkpoint pins and future approved model/resource comparisons. |
| R-16 Fair experiments | H-01–H-05, fixed/random/coverage/uncertainty/learned arms, scale ablation, stopping, held-out groups, paired power and sensitivity. |
| R-17 Metrics | Geometry, masks, pose, appearance, scale, volume, coverage, cost, confidence, uncertainty, generalization, failure and resource endpoints. AR placement/drift still require future device verification. |
| R-18 Architecture | Versioned contracts, scoped backend, local canonical stores and worker capabilities retained. Keep large data out of Git. |
| R-19 Resources and recovery | Record budgets, attempts, latency, CPU/GPU/RAM/VRAM, time and failure, artifacts and restore. Verify actual performance, safe retry and P50/P95 later. |
| R-20 Research platform | Keep guided capture, session recovery, result/version lineage, evidence, research visualization/AR and usability obligations. No new surface behavior here. |
| R-21 Control Center | Maintain private scoped review, data/experiment lineage, budgets, audited versioning and protected results. |
| R-22 Protection | Rights/privacy controls, minimum access and secrets, guarded decisions, audited lineage, independent Locked Test and GitHub/CI. |
| R-23 Reproducibility | Immutable pins and transformations, source/rights notices, restore proof and independent rerun. Preserve previous reports, source checksums and review records. |
| R-24 Per-image evidence | Attempt and original pins, preprocessing/mask/pose/depth/calibration, revisions, scale/quality/materials, missing support, failure/reasons, cost, code/config/model/weights/experiment identity. |

[Registered requirements](../stage-01/01.02-REQUIREMENTS.md) · [Stage 12 crosswalk](../stage-12/REQUIREMENTS-CROSSWALK.md) · [Stage 13 forms](../../05-datasets/stage-13/ACQUISITION-TEMPLATES.md)

## Approved changes consulted

| Changes | Disposition carried into this draft |
| --- | --- |
| [CR-001](https://github.com/Ayham823/MenuAR-AI/issues/146), [002](https://github.com/Ayham823/MenuAR-AI/issues/148), [003](https://github.com/Ayham823/MenuAR-AI/issues/150), [004](https://github.com/Ayham823/MenuAR-AI/issues/152) | Earlier bounded transitions and provisional contracts retain their independent review and archive limitations. Prior evidence and final model decision remain protected. |
| [CR-005](https://github.com/Ayham823/MenuAR-AI/issues/154), [006](https://github.com/Ayham823/MenuAR-AI/issues/156), [007](https://github.com/Ayham823/MenuAR-AI/issues/158) | Result-driven evidence eligibility, modular ports and unified plan coexist with the eight engines, core T4/T5 and independent references. |
| [CR-008](https://github.com/Ayham823/MenuAR-AI/issues/160), [009](https://github.com/Ayham823/MenuAR-AI/issues/163) | Manual external model results only, synthetic RDLS foundation and no direct provider integration or rights assumption. |
| [CR-010](https://github.com/Ayham823/MenuAR-AI/issues/165), [011](https://github.com/Ayham823/MenuAR-AI/issues/166), [012](https://github.com/Ayham823/MenuAR-AI/issues/168) | Two active local surfaces, deferred accounts/restaurants, protected operations and Stage 09 synthetic lineage/recovery. |
| [CR-013](https://github.com/Ayham823/MenuAR-AI/issues/170), [014](https://github.com/Ayham823/MenuAR-AI/issues/172), [015](https://github.com/Ayham823/MenuAR-AI/issues/174) | Preserve Stage 10 hypotheses/comparators, Stage 11 pinned source rights, Stage 12 model and equipment review, and the S15/S16 decision boundary. |
| [CR-016](https://github.com/Ayham823/MenuAR-AI/issues/176), [017](https://github.com/Ayham823/MenuAR-AI/issues/177) | Separate draft preparation. Verified main carries the provisional CR-017 merge. Independent approval and exact-commit verification remain required for formal registration. Open CR-017 obligations carry forward. |

Preserve WorkStages Gate 01 after S16 (Research & Feasibility), Gate 02 after S20 (Multi-View Foundation), Gate 03 after S23 (Continuous Intelligence), Gate 04 after S29 (Learned Decision), Gate 05 after S33 (Integrated Product), Gate 06 after S34 (Scientific Validation), and Gate 07 after S35 (Final Delivery). This draft closes none.

## Review record

The final review requests map to [capture, equipment, reference and resource scenarios](../../05-datasets/stage-13/OPERATIONAL-SCENARIOS.md), [six dated source receipts](../../05-datasets/stage-13/SOURCE-RECEIPTS.md), and [fixed T4 reference support](../../05-datasets/stage-13/TRAINING-TARGETS.md#fixed-reference-support-and-output-failures). The draft PR records exact-commit verification and outstanding engineering obligations. [Owner review](https://github.com/Ayham823/MenuAR-AI/pull/179#issuecomment-7413380193)

Reviewed the originals, Stage 01–12 relevant requirements and evidence, CR-001–017, and current capture, camera, decision, evidence and RDLS types. Stage 10, Stage 11 and Stage 12 source evidence stays intact. Candidate terms are reported publisher statements, and operation rights, human/supervisor acceptance, security review, resource suitability and qualification criteria remain open. Engineering CI on this draft checks the unchanged synthetic foundation, not scientific or rights acceptance. Stage 14 remains subject to a separate decision.
