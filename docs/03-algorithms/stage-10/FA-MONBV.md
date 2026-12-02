# FA-MONBV preliminary formulation

**Proposal v0.1 · T4 · R-03, R-05–09, R-12, R-14–17, R-24**

At each eligible capture prefix, predict the benefit of a feasible next view across five objectives and subtract capture cost. The proposal draws on learned exploration, information gain, coverage and task-conditioned utility. Food or semantic utility alone is insufficient to distinguish the study from neighboring work. [GenNBV](https://arxiv.org/abs/2402.16174) · [FisherRF](https://arxiv.org/abs/2311.17874) · [Bayesian task-specific NBV](https://arxiv.org/abs/2605.05095) · [Coverage optimization](https://chengine.github.io/nbv_gym/)

## Runtime state and admissible actions

Let `x_t = (I_t, C_t, M_t, Z_t, U_t, B_t)` represent accepted image evidence, camera/pose estimates and quality, masks/components, the partial reconstruction and its metric estimates, per-region uncertainty and support, and remaining image/time budget. Include preprocessing, version and timestamps in lineage. Represent observed, inferred, missing and inconsistent regions explicitly. Candidate views `v ∈ V_t` use a pose in the current reconstruction frame, visibility/occlusion estimates and reachability, blur/lighting/overlap risk, plausible user effort and remaining budget. Candidate generation must use only information available at that step. Simulator geometry or test scans can define retrospective labels only under separate access.

Choose among feasible views and corrective actions. Initial collection precedes evidence-supported multi-view preview. A single view can initialize intake, and initial consistency and sufficiency remain to be verified later. Per-view capture and reconstruction update are separate from final high-fidelity reconstruction. Actions can request a retake, calibration, correction, a feasible new view, completion or an incomplete stop. [Master ``03–04](../../00-project/references/MenuAR_AI_Master.docx) · [Pipeline evidence](../../02-architecture/stage-09/FOUNDATION-INTEGRATION.md)

## Targets and scoring

For each gain `j ∈ {geometry, scale, texture, coverage, semantics}` define a higher-is-better, task-appropriate quality function `q_j`. On an independently referenced training dish, replay each eligible candidate from the same frozen partial state:

~~~text
Δ_j(t,v) = q_j(update(x_t,v), reference_j) − q_j(x_t, reference_j)
g_j(x_t,v) = E[Δ_j(t,v) | runtime observations x_t, candidate v]
U(x_t,v) = Σ_j w_j E[normalize_j(Δ_j) | x_t,v] − λ E[cost(t,v) | x_t,v]
~~~

| Gain | Candidate before/after label | Main check |
| --- | --- | --- |
| Geometry | Reduction in symmetric surface error or increase in surface F-score under fixed sampling | Use reference surface and compare at physical scale when available. Report shape-only alignment separately. |
| Scale | Reduction in dimension error, with volume or log-scale error reported separately | Score against independent dimensions. Preserve input calibration provenance. |
| Texture | Improvement in appearance error on held-out, calibrated viewpoints | Match lighting/exposure, masks and cameras. Prevent color/geometry confounding and leakage of target RGB. |
| Coverage | Increase in reference surface observed at usable resolution or reduction in unsupported area | Preserve visibility masks. A generated region earns no observed coverage. |
| Semantics | Improvement in component-level IoU or completeness on independently annotated observable regions | Keep class confidence and annotator disagreement. Exclude absent or unlabelled regions from this target. |

Cost represents total view effort, such as capture delay, movement, failed attempts and update latency under the proposed policy. Define cost observables and units separately and normalize using development data. Use actual times only in a later authorized live study. Replay uses a declared effort proxy. Include an invalid or failed capture outcome in expected utility or as an explicit admissibility constraint. Preserve negative gains and failures. Mask missing labels in the loss, report missingness and require sufficient support before ranking. A missing objective does not count as zero evidence.

Fit normalization on Train, such as a robust positive scale per gain with a prespecified clipping rule, and freeze it with weights on Validation. Non-negative gain weights with sum one are a candidate convention. Sweep weight sensitivity on Validation, record Pareto trade-offs and compare to equal-weight and cost-blind variants. Lock weights, normalization, eligibility rules and cost units before evaluation. Use a validated predictive uncertainty bound or constraint for decision confidence, with covariance or ensemble uncertainty when feasible. Keep the five gains and the cost term visible.

## Fitting, stopping and evidence

Start with simple supervised per-objective regressors or a small shared feature encoder with masked heads. Compare a frozen feature baseline against a small trainable predictor if later budgets and rights allow. Use dish-grouped replay, matched partial-state references, calibrated uncertainty and status labels. Richer pose encoders or training policies remain candidates. Record candidate probability, reference/method provenance, transform, feature version, normalized and raw gain, cost, confidence, alternatives and the reason for action. Avoid implicit training on evaluation outcomes. [RDLS](../../06-training/RESULT-DRIVEN-LEARNING.md)

Declare completion only when product evidence criteria are met and no feasible view is likely to add enough value under a validation-frozen rule. If critical scale, geometry or component evidence is missing, request calibration or an eligible view where possible. Distinguish insufficient evidence, lack of feasible views, budget exhaustion and recovery failure. A completion decision should be evaluated at matched caps and a common independently scored target. Thresholds, weight values, prospective utility criteria and model selection remain later decisions. [Comparator protocol](../../07-experiments/stage-10/PROTOCOL-PROPOSAL.md)
