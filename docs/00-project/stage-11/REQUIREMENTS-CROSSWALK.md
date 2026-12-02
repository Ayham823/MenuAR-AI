# Stage 11 requirements and progress crosswalk

**Revision 1 · 2 December 2026.** Additive to the registered [R-01–R-24](../stage-01/01.02-REQUIREMENTS.md) and [Stage 10 crosswalk](../stage-10/REQUIREMENTS-CROSSWALK.md). The original requirement IDs, owners/scope and future stage/gate trace continue to apply. Each source finding below has assessment status. Existing implemented foundation and synthetic-only evidence retain their registered status. New integration, benchmarks and research acceptance are planned or deferred. No new approval.

| ID | Requirement | Delivery and gates | Stage 11 static evidence | Remaining verification |
| --- | --- | --- | --- | --- |
| R-01 | Integrated objective | S18–S34 | Architecture fit and build options only | Qualify actual food-to-3D capture, dimensions, mesh and AR using independent evidence. |
| R-02 | Eight replaceable engines | S04, S09, S17 · G01 | Source-backed interface mapping | Exercise exact adapter revisions and preserve engine/config/weight provenance. |
| R-03 | Capture and food segmentation | S18 | FoodSAM, SAM 3, PIQ, OpenCV, fixed-angle precedents | Compare class/ignore maps, prompt and pose availability, capture rejection and correction. |
| R-04 | Reviewed corrections and lighting | S18, S23, S28 | Static failure and input-provenance boundaries | Exercise lighting, occlusion, re-take and append-only mask/measurement corrections. |
| R-05 | Pose, calibration and depth | S19, S34 · G06 | OpenCV, COLMAP, Depth Pro, MoGe and geometry interfaces | Validate pose direction, pixel intrinsics, scene/device conventions, scale and alignment. |
| R-06 | Incremental reconstruction | S20–21 · G02–G03 | Open3D, COLMAP, StreamVGGT compared statically | Verify multi-view readiness, ordered updates, cache invalidation and separate final reconstruction. |
| R-07 | Metric dimensions and confidence | S22, S27 · G03–G04, G06 | Food scale, metric prior and measured reference sources | Measure physical module error and uncertainty with independent references, including color/depth conflicts and missing inputs. |
| R-08 | Quality, evidence and uncertainty | S23 · G03, G06 | Metric and failure source review | Calibrate on eligible data. Audit observed, estimated, inferred and unsupported evidence. |
| R-09 | Next best view and stopping | S24–29 · G04, G06 | Comparator source and actionable causal constraints | Qualify simple and strong candidates, attempt/time accounting, scale objective and failure/stop policy. |
| R-10 | Mesh, textures and publish eligibility | S31 · G05 | UV, Blender, glTF and geometry assessment | Check reproducible topology, units, UV, PBR, formats, licenses and device behavior. |
| R-11 | True-scale device AR | S33–34 · G05–G06 | Viewer and native endpoint docs plus validator source | Physically verify scale/placement/drift per asset and device profile. |
| R-12 | FA-MONBV scientific validation | S10, S25–26 · G01, G04, G06 | Closest comparator sources and fallback review | Keep five gains plus cost and independent reference targets. Obtain scientific and supervisor review. |
| R-13 | Candidate and rights review | S03, S11–16 · G01 | 40 pinned snapshots and code, rights and feasibility matrices | Produce exact model/weight cards, approved comparable runs and final S16/G01 review. |
| R-14 | Data rights and independent references | S13–14 · G01, G06 | Sources help define eligibility and reference tool options | No acquisitions here. Validate dataset/asset/derivative permissions, group split, measurement and custody. |
| R-15 | Core research training | S25–27 · G04, G06 | Training/replay and project-owned heads as options | Qualify targets, CPU scaling, checkpoint lineage, scientific objectives and training permissions. |
| R-16 | Paired experimental comparisons | S13, S24, S26–29, S34 · G06 | Fixed, hindsight and prospective arm constraints | Pre-register H-01–H-05, controls, causal inputs, equivalent time, modality strata and unverifiable cases. |
| R-17 | Evaluation measures | S34 · G06 | Static quality/geometry/scale/runtime/tool evidence | Confirm endpoints, measurement budgets, effect sizes, error and qualification criteria. |
| R-18 | Versioned modular foundation | S04–09, S17 · G01 | Existing platform and hypothetical adapters | Keep canonical data, workflow and locks through later integration. No new service approved. |
| R-19 | Operational feasibility | S08, S17, S21, S34 · G06 | Author dependency workload and resource risks | Measure actual host CPU/RAM/VRAM/storage/latency and define separate spending approval. |
| R-20 | Research interface and results | S07, S32–33 · G05 | Viewer and format assessment scoped to research | Retain registered result/QR trace, access boundaries and mobile fallback. CR-010 controls activation. |
| R-21 | Master Control Center | S07, S17, S32 · G05 | Registry and RDLS integration plans only | Expose scoped verified events under existing APIs. Preserve role/ownership and review gates. |
| R-22 | Security and locked evaluation | S08, S17, S32, S34 · G06–G07 | Code reuse and source execution risks recorded | Review artifacts, dependency pins, least privilege and independent Locked Test custody. |
| R-23 | Versions and independent reproduction | S06, S08, S35 · G07 | Pinned code/rights and forward verification record | Capture data/weights/config/attempt evidence and independent rerun. Archive witness and backup remain open. |
| R-24 | Per-image evidence | S18–23, S28, S32 · G03–G05 | Compatibility study on per-observation provenance | Link raw, accept/reject, camera/mask/reference, quality/cost and model state or unavailable evidence. |

The [source dossiers](../../01-research/stage-11/SOURCE-ASSESSMENT.md), [engine mappings](../../02-architecture/stage-11/ENGINE-INTEGRATION.md), [comparator assessment](../../01-research/stage-11/COMPARATOR-ASSESSMENT.md), [licenses](../../01-research/stage-11/LICENSE-AND-RIGHTS.md) and [feasibility](../../01-research/stage-11/RESOURCE-AND-RISKS.md) support these dispositions. S11 does not change the established 35 stages, eight engines or seven gates. Stage 16 and Gate 01 remain the selection boundary. Independent scientific, engineering, security, supervisor and archive evidence remains pending where applicable. [WorkStages](../references/MenuAR_AI_WorkStages.docx) · [CR-014](https://github.com/Ayham823/MenuAR-AI/issues/172)
