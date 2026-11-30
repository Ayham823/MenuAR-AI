# MenuAR AI — Project Scope & Reference Baseline

- Task: 01.01 — Project Scope & Reference Baseline
- Baseline ID (proposed): SCOPE-2026-11-30-v1.0
- Date: 2026-11-30
- Status: Baseline submitted for independent team review. Registration on `main` and Task 01.01 closure remain pending.

## 1. Authoritative references

| Source | Authority | SHA-256 |
|---|---|---|
| [MenuAR_AI_Master.docx](references/MenuAR_AI_Master.docx) | Vision, scope, functional and research requirements | `34215566d3b5accab3321c7e8d02dfb4c42bdfa8c6c2b62a15f267998c7262c0` |
| [MenuAR_AI_WorkStages.docx](references/MenuAR_AI_WorkStages.docx) | Execution order, deliverables, gates and verification | `c061785c5ada249304fc12ff591794ee6176245c6356935a46cd3eca67ecd543` |

Both Word files are byte-identical to the supplied originals. The supplied file `MenuAR_AI_Master.docx` matches the digest recorded under `MenuAR_AI_Master(1).docx` in the supplied scope draft.

The new Master and WorkStages govern future MenuAR AI execution. Use the Master for scope and requirements and WorkStages for execution order, deliverables, gates and verification. Apply these references when legacy plans differ, and document conflicts through change control. Preserve legacy plans, implementation and experiment records for traceability. Any prior result carried forward requires evidence and review under the applicable baseline criteria.

## 2. Project identity and mission

**MenuAR AI — Food-Aware Active 3D Reconstruction, Intelligent Capture & True-Scale AR.**

Develop an evidence-aware system that reconstructs real food from multiple real images, evaluates geometry, appearance, coverage, scale and confidence, recommends the next useful capture or corrective action, and produces a high-fidelity 3D asset for true-scale AR when evidence and device support allow.

Collect accepted, mutually consistent views until they provide enough evidence for a valid initial multi-view reconstruction. While gathering that evidence, record each image and its disposition, show the current capture state, and guide the next capture or corrective action. Once the initial reconstruction is available, update and evaluate the preview after every subsequent accepted image. Run the separate final reconstruction when the evidence supports it. Define the first-preview acceptance criteria during requirements and feasibility review.

## 3. Core scope

| Engine | Required responsibility |
|---|---|
| E01 Capture & Food Intelligence | Guided angle/distance/elevation, food/component understanding and segmentation, quality checks, image acceptance and retake, varied backgrounds and human correction |
| E02 Spatial Intelligence | Intrinsics, camera poses, depth, coordinate alignment, multi-view consistency, coverage, occlusion, deformation checks and device robustness |
| E03 Incremental Reconstruction | Multi-view and incremental reconstruction, fast preview and separate final reconstruction, component-aware geometry |
| E04 Metric Intelligence | Scale fusion, learned scale estimation, known physical reference, dimensions, volume and confidence; request calibration if evidence is insufficient |
| E05 Quality & Evidence Intelligence | Per-image and component evaluation, observed/inferred/unknown, seven confidence dimensions, uncertainty calibration, OOD and unsupported-region detection |
| E06 Adaptive Decision Intelligence | FA-MONBV, next-best-action, adaptive capture selection, correction, stopping and explainable decision logs |
| E07 Final High-Fidelity Reconstruction | Geometry refinement, mesh, UV, PBR, texture baking, color/light calibration and automatic validation |
| E08 True-Scale AR | Interactive Web 3D Viewer, iOS Quick Look with USDZ, Android Scene Viewer and WebXR, true-scale placement, and checks for scale, placement, stability and drift on target devices. Provide a 3D fallback where AR is unavailable. |

Core requirements across engines include model adapters and versioned contracts, data lineage and registries, real and Blender synthetic data, independently verified reference measurements, dish-level separation of train/validation/locked test, reproducible training and evaluation, infrastructure and cost measurement, testing, CI/MLOps and documentation from the start. Measure update latency and report P50/P95 with resource use. Preserve session and job state and checkpoints for safe retries, resumption and tested recovery.

**Per-image capture record** (Master §12 and WorkStages execution rules). For each image, preserve the evidence and session state, including the acceptance, rejection or retake decision. The record includes the following fields.

- Original image, processed image and segmentation masks.
- Camera pose, view angle, depth and calibration.
- Reconstruction state before and after the image.
- Physical dimensions, scale sources and confidence.
- Geometry and appearance quality, coverage, and materials or textures.
- Missing regions and inferred regions, with their observed, inferred or unknown evidence status.
- Decision, its reason, supporting evidence, confidence and alternatives.
- Processing time and memory use.
- Model, weight, data and code versions, settings and experiment ID, with links to the source images and evidence.

Record improvement, regression and failure. When an image is rejected or the session is still collecting evidence for the first preview, record which artifacts or measurements are unavailable and why.

The core website includes Home / AI Studio, AI Levels / AI Evolution with runnable and measurable releases and per-level generation, Compare & AR, Interactive 3D Inspector, guided capture, progressive preview, missing-region and confidence visualization, and a unified design system. Provide a QR code per AI level and per result as required by Master §10. Carry the result/version association through Stage 33 AR verification. The customer QR menu remains a supporting restaurant feature.

Core Master Control Center: overview, models/pipeline, capture/scale, quality/decision rules, datasets, training, model/experiment lab, versions, 3D/AR, documentation, project management, infrastructure/costs and administration. Versioned settings, role-based access, audit/rollback, protected results, and sensitive-operation confirmation are required.

## 4. Research boundary

Question from Master §04: Can learned, food-specific adaptive capture improve geometry, physical scale and texture compared with conventional capture strategies using the same or fewer images?

- Core research: FA-MONBV (T4), learned metric scale (T5).
- FA-MONBV scores candidate views using five gain objectives for geometry, scale, texture, coverage and semantics, and subtracts one capture-cost objective covering the time, effort and cost of taking the view. Define the labels, cost measurement and weighting in the research protocol.
- Supporting research: FAAR adaptive reweighting (T8), T6 reconstruction/texture and T7 quality/uncertainty, subject to feasibility.
- Study only: T1 food understanding, T2 image quality, T3 camera/depth training. This classification refers to training tracks, not the core engine capabilities.
- Core comparison: fixed, random, coverage-based and uncertainty-based policies; learned policy; scale ablation; adaptive stopping; unseen-food/device tests.
- Equal starting state, reconstruction engine, dishes and image budget for policy comparisons; independent references; dish as unit of analysis. Preserve failures and negative findings.
- No established novelty, superiority, real-time latency or metric accuracy claim at baseline. Primary metric, effect size, sample size, numerical acceptance thresholds and final protocol are pending feasibility and review; freeze before locked test.

## 5. Scope categories

- **Core:** all items marked أساسي in the Master reference, not only the summary above.
- **Supporting:** optional depending on feasibility, including restaurant owner dashboard, dish/price management, approval and publishing, customer QR menu, ordering, FAAR and additional supporting training, automation and GPU scheduling.
- **Study:** candidate papers, products, models, external datasets, and methods marked للدراسة. Evaluate candidates before adoption. Make final selections during Stage 16 using the Stage 15 benchmarking evidence.
- **Future/outside core:** intelligent/live video capture and advanced reinforcement-learning capture policy (Master §13).

## 6. Execution baseline

| Phase | Stages |
|---|---|
| Initial foundation | 01–09 |
| Research, selection and architecture | 10–17 |
| Continuous intelligence | 18–24 |
| Training and research decisions | 25–30 |
| Product, evaluation and delivery | 31–35 |

The architecture remains provisional through benchmarking. Stage 16 produces the final model and component selection, architecture decisions and integration strategy. Gate 01 follows Stage 16 and reviews the decision and its evidence. The seven verification gates follow Stages 16, 20, 23, 29, 33, 34 and 35. Task and gate closure requires evidence and review.

## 7. Decisions and open items

- The governing references and their exact hashes are recorded in §1.
- Proposed operational baseline ID and Markdown filename are implementation conventions, not original source requirements.
- Open: team member assignment, budget, hardware capacity, dataset availability/licensing, independent references, numerical thresholds, model selection, schedule, and supervisor review where needed.
- Changes: record a change request, reason, affected requirements, dependencies/resources and approval before altering the baseline.

## 8. Task 01.01 verification

- [x] Identify both original references and their roles.
- [x] Compute SHA-256 hashes of both supplied originals.
- [x] Record scope categories, engines, research boundary and initial execution status.
- [x] Locate the existing Ubuntu checkout and inspect its Git state and project assets. See the [verification report](TASK-01.01-VERIFICATION.md).
- [ ] Verify baseline registration on `main` and record the commit or PR.
- [ ] Record independent team acceptance or required revisions.

Next task: 01.02 — detailed requirements and scope classification, retaining traceability to every Master section.
