# Provisional selection criteria and risk register

## Mandatory eligibility gates

Record each gate as **pass with evidence**, **fail for the defined use**, or **unknown**. An unknown blocks ranking or use until resolved. A paper-only research reference can inform design while its implementation remains ineligible.

| Gate | Minimum record before later evaluation or consideration |
| --- | --- |
| Identification and custody | Pinned code, package graph, exact weights and configs, artifact integrity, legal acquisition and verified split/role boundary. |
| Rights | Separate conditions for source, library, weights, base models, data, adapters, training, model/output derivatives, use and distribution. Jurisdiction, AUP and access approvals recorded. No inferred permission from public card or broad code license. |
| Safety and causal fit | Input-only camera observations, no privileged reference/Locked Test signal in ranking, explicit data purpose, typed I/O, units, invalid states and bounded failures. |
| Environment and budget | Reproducible install and a bounded development-only executable path on an authorized OS/device. Scale memory, runtime, storage, power and cost against approved limits. No cloud funding inferred from published estimates. |
| Comparable evidence | Shared observation and time budgets, independent references, repeatability and an interpretable matching comparator. Document eligibility, scoreable strata, out-of-domain behavior and handling of missing sources. |

## Optional comparisons after eligibility

For later S15 evidence use measured values with uncertainty or reviewed ordinal levels and explicit rationale. Preserve **unknown** values and negative results. If a missing outcome prevents a comparable difference, record unresolved rather than assigning zero. Normalize per comparable device and modality, then compare candidate-specific uncertainty and Pareto trade-offs. Do not set role-specific thresholds before the appropriate review. [Equipment feasibility](EQUIPMENT-AND-COMPUTE.md)

| Criterion | Evidence for judging it | Present Stage 12 disposition |
| --- | --- | --- |
| Scientific suitability and domain relevance | Paired H-01–H-05 results on authorized grouped food images, with reference and declared stratum. | All source claims external to MenuAR. |
| Geometry, texture and metric scale | Independent state/mesh and dimensions, separately assessed appearance/observations, calibration and closure. | Predicted/relative/metric output categories only. |
| Incremental evidence and suitability for training | Causal update and versioned state tests, controlled ablation, transfer, holdout and reproducibility. | Source/recipe and option review. |
| Confidence and failure integrity | Calibrated coverage–risk, out-of-distribution checks, documented missing/unscoreable/session recovery. | Native confidence signals and future controls, no project calibration. |
| Resources and latency | Cold/warm timing, peak RAM/VRAM, storage/cache and observed quality at matched limits. | No candidate benchmark measurements. |
| Compatibility, maintenance and integration | Platform matrix, known dependency/runtime revisions, breaking changes, exact conversion and recovery complexity. | Dated upstream docs and pins only. |
| Reuse and derivative rights | Specific operation clearance beyond eligibility, long-term upgrade and distribution obligations. | License conditions and evidence gaps recorded separately. |

For sensitivity, proposed comparison profiles may put greater emphasis on scientific endpoints or constrained host fit after the same hard gates. One illustrative design assigns combined scientific/domain, practical/resource, and maintenance/integration weights of 0.60/0.25/0.15 versus 0.40/0.45/0.15. These are scenario weights, not agreed scores. If an anonymous pair trades +0.20 measured scientific suitability for −0.20 practical fit with equal integration, weighted difference changes from +0.07 to −0.01. That hypothetical example shows why weighted order is review-dependent. Publish Pareto front, weight ranges and rank reversals only once eligible measured values exist. Final choice remains Stage 16 and Gate 01.

## Dependency risks and fallback

| Risk | Trigger and evidence to collect | Fallback |
| --- | --- | --- |
| License and access mismatch | SAM 3/3.1 and commercial VGGT metadata are public while checkpoint/card access is gated. StreamVGGT, DUSt3R and MASt3R have NC/SA considerations. Hunyuan has custom terms. Depth Pro 2 excludes product development and requires deletion of covered copies after termination, which can conflict with research retention and archive custody. | Use cleared scope-specific alternatives or independently designed primitives or heads. Keep Depth Pro 2 reference-only pending a compatible intended use and rights/custody review. [License details](CHECKPOINTS-AND-RIGHTS.md#apple-depth-pro-2-model-license) |
| Temporal and model revision drift | Snapshot dates, changed card terms, HF aliases and model pairs differ. Original loader may fetch on first call or depend on remote code. | Pin every component and verify artifact digests offline with guarded staging. Retrieve no weights in S12. |
| Hardware or ABI mismatch | Iris Xe lacks verified CUDA. Rasterization, FlashAttention, sparse kernels or older Python/Torch/CUDA assumptions differ from project CPU lock. | Bound CPU classical and small-head path. Evaluate approved optional GPU separately in S15. |
| Scale/reference leakage | Inputs or similarity alignment obscure physical error, hidden targets leak through simulator or teacher. | Use causal allowlists, per-modality controls, independent references and metric rigid transform checks. |
| Model/inferred geometry presented as observed | Generative assets, strength of visualization and output units do not supply physical evidence. | Explicit observed/inferred masks, observed-only fallback and physical AR validation. |
| Leakage or biased reuse | General pretraining includes undocumented content, train/validation duplicates or prior dataset restrictions. | Dish/device/group quarantine, detect known provenance similarity, preserve exclusions and negative evidence. |
| Scope, effort and custody | Valuable baselines may require prohibited compute, access or unavailable archive copy. | Record reason/stage for deferral, maintain fallbacks and preserve originals. No benchmark substitution based on reported speed. |

[Checkpoint and rights matrix](CHECKPOINTS-AND-RIGHTS.md) · [Research comparator boundary](../../01-research/stage-11/COMPARATOR-ASSESSMENT.md)
