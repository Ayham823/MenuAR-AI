# MenuAR AI — project map and research context

[Project Home](https://github.com/Ayham823/MenuAR-AI/issues/189) is the single live management entry point. The following groups are a readable map, not replacement stage numbers or a new research plan.

> **Development paused — organization only.** First read [Project Home](https://github.com/Ayham823/MenuAR-AI/issues/189) and obey its live owner decision. No new task claims, implementation, capture, model execution, training, releases, merges or stage advancement until explicit owner resumption. Historical instructions below apply only after resumption and applicable approvals. Preserve existing work and report its state; do not discard it.

## What we are building

Real food photographs → capture and camera understanding → progressive 3D reconstruction → next useful view → quality and physical measurements → realistic 3D asset → true-scale AR. The two current surfaces are Research & AI and Master Control Center; commercial restaurant functionality is deferred.

## One roadmap

| Plain-language area | Formal stages and purpose | Status |
| --- | --- | --- |
| Foundation & platform | S01–S09: scope, environment, early research, contracts, API/storage, training foundations, UI, testing/security, integration | Provisionally registered; integrated authored engineering baseline |
| Data & references | S10–S16: literature, open source, models, protocol, data, benchmarks, build/reuse selection | S10–S13 registered; S14 current and paused; S15–S16 not authorized |
| Real-food reconstruction | S17–S23: platform, capture, spatial, multiview, incremental reconstruction, metric intelligence, quality | Future formal stages; bounded early prototype work integrated, real food pending |
| Adaptive capture | S24, S28–S29: next-view baselines, correction and stopping | Preliminary authored heuristic; registration failures retained |
| Training & evaluation | S25–S27, S30: training data, FA-MONBV, scale and FAAR/supporting learning; S34: scientific validation | Future gated work |
| Final quality & AR | S31–S33: high fidelity, website/control center, physical AR | Future |
| Delivery & academic presentation | S35: final report, reproducibility and delivery | Future |

Formal acceptance gates remain exactly as in WorkStages: G01 after S16, G02 after S20, G03 after S23, G04 after S29, G05 after S33, G06 after S34, G07 after S35. Never confuse engineering integration with gate acceptance.

## Research inventory (preserved, not claims of novelty)

| Area | Research candidates and their boundaries |
| --- | --- |
| Food-specific reconstruction | Custom Food Neural 3D Architecture; Food-Aware Multi-Task Learning; Sparse-View & Component-Level Reconstruction; Differentiable & Inverse Rendering; Component Error Learning |
| Active perception and decision | View Interaction Learning; Neural World Model; FA-MONBV 3.0; Multi-Step Policy Optimization; Joint Reconstruction & Capture Learning; Adaptive Correction & Stopping; View–Light Optimization |
| Reliability and learning | Self-Supervised Learning; Risk-Controlled Reconstruction; Learned Metric Scale; FAAR; RDLS |
| Future research | RT-AGC; Dynamic 4D; Food Digital Twin |

T4 FA-MONBV and T5 learned metric scale are core research. T1–T3 study areas, T6–T8 supporting research remain as documented. These are candidate directions, not accepted contributions, scientific results, or authorization to implement or train. Preserve the original descriptions and dependencies.

## Team organization — roles, not assignments

The existing three workstreams are research/data/training (R), AI/3D/spatial engineering (A), and platform/UX/operations (P). See [team responsibilities](../00-project/stage-01/01.05-TEAM-RESPONSIBILITIES.md). Ayham, Mohand and Ruad are the three students. Named lead assignments and reviewers remain pending owner agreement. Mohand's existing contributor PRs #187 and #194 stay with their original author; no new assignments are inferred. ChatGPT and Codex assist, but do not replace independent human review or the supervisor.

## Proposed team division — owner approval required

| Student | Proposed lead | Proposed focus after resumption |
| --- | --- | --- |
| Ayham | AI, 3D and integration (A), plus project coordination | Capture-to-reconstruction pipeline, adaptive decisions, integration, priorities and scope decisions |
| Mohand | Platform and engineering verification (P) | Research interface, capture diagnostics, test automation and reproducibility; preserve existing contributor PRs |
| Ruad | Research, data and training (R) | Source and reference qualification, experimental protocols, metrics, dataset preparation and approved training/evaluation |

This allocation is a proposal, not an assignment or evidence of anyone's availability or skill. Confirm with all three students. Use a separate qualified reviewer for each deliverable; nobody independently approves their own work. Supervisor feedback and rights, reference and Locked Test custody remain independently controlled. No named custody, permission, review approval or external contact is inferred.

## Where to look

- Live owner status, hold, pending decisions and team coordination: [Project Home](https://github.com/Ayham823/MenuAR-AI/issues/189).
- Technical evidence: [PROJECT_STATUS](../../PROJECT_STATUS.md); pending queue: [NEXT_WORK](../../NEXT_WORK.md).
- Historical issue/branch/PR inventory: [EXECUTION_HISTORY](EXECUTION_HISTORY.md).
- Authoritative academic sources: [Master](../00-project/references/MenuAR_AI_Master.docx), [WorkStages](../00-project/references/MenuAR_AI_WorkStages.docx), [unified plan](../00-project/CR-007-UNIFIED-EXECUTION-PLAN.md), [Master backlog](../00-project/stage-01/01.06-MASTER-BACKLOG.md), [dependencies](../00-project/stage-01/01.07-DEPENDENCIES.md).

<details>
<summary>Original technical context and governing links (preserved)</summary>

# Master context — authoritative index

Mission: reconstruct real food from multiple real images, guide capture, incrementally update a reconstruction, estimate physical scale with uncertainty, and deliver an evidence-qualified 3D/AR asset. Do not invent unseen food as observed truth.

- [Scope](../00-project/PROJECT_SCOPE.md), [Master](../00-project/references/MenuAR_AI_Master.docx), [WorkStages](../00-project/references/MenuAR_AI_WorkStages.docx), [unified plan](../00-project/CR-007-UNIFIED-EXECUTION-PLAN.md) govern requirements, 35 stages, dependencies and seven gates. Approved CRs govern later scope clarification.
- Engines: E01 capture/food, E02 spatial, E03 incremental reconstruction, E04 metric, E05 quality/evidence, E06 adaptive decision, E07 final high-fidelity, E08 true-scale AR. Provisional modular hybrid design; select models using Stage 15 evidence and Stage 16 decision. [Architecture](../02-architecture/stage-04/ARCHITECTURE.md).
- Core T4 [FA-MONBV](../03-algorithms/stage-10/FA-MONBV.md): geometry, scale, texture, coverage, semantics gains minus capture cost; T5 [learned metric scale](../03-algorithms/stage-10/LEARNED-METRIC-SCALE.md). T1–T3 study, T6–T8 supporting including FAAR. [RDLS](../06-training/RESULT-DRIVEN-LEARNING.md) is reference-aware infrastructure, not automatic self-training. [Training targets](../05-datasets/stage-13/TRAINING-TARGETS.md) govern independent references and before/after gains.
- Real data primary; authored Blender controls supplement. Distinguish observed/inferred/unknown, missing truth from failed predictions, and development from independent Locked Test. Never treat generated views or teacher outputs as measured truth.
- [CR-008](https://github.com/Ayham823/MenuAR-AI/issues/160): manual external GPT/Claude results only, governed import; no direct provider APIs. [CR-010](https://github.com/Ayham823/MenuAR-AI/issues/165): Research & AI Platform and Master Control Center active; commercial and account features deferred. Future RT-AGC, unified food-aware multi-task research and startup directions are not current commitments.
- [Documentation map](../README.md) indexes research, models, data, training, evidence and all other domains. [Status](../../PROJECT_STATUS.md) and [queue](../../NEXT_WORK.md) link live evidence.

This is deliberately a navigational summary, not a duplicate Master or replacement for the original references.


</details>
