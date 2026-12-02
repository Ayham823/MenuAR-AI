# Learned metric scale preliminary formulation

**Proposal v0.1 · T5 · R-05–08, R-12, R-14–17, R-24**

The project will test learned scale and source fusion on food with independently measured reference dimensions and volume where available. Reconstruction from unanchored image geometry can preserve shape under a global similarity while leaving absolute size undetermined. A network estimate can supply a size prior. An observed physical reference, metric sensor or known stereo baseline supplies different evidence. The protocol keeps those conditions distinct. [Structure-from-Motion Revisited](https://colmap.github.io/) · [Metric3D v2](https://arxiv.org/abs/2404.15506) · [Reference-free egocentric stereo](https://arxiv.org/abs/2610.12735)

## State, sources and targets

For a consistent reconstruction frame, use `p_m = s R p_scene + t`, with `s > 0` in metres per scene unit and declared orientation/translation. Linear dimensions scale by `s`, areas by `s²` and closed volumes by `s³`. Treat inconsistent depth, alignment, deformation or non-uniform scale as validity failures. Declare reference conventions for length/width/height, segmentation boundaries, support plane, volume closure and when parts are too occluded to measure.

| Source | Candidate estimate | Provenance and validity |
| --- | --- | --- |
| Known-size object | `s_ref = D_m / d_scene` for registered endpoints or equivalent fitted calibration geometry | Record physical dimension uncertainty, object/plate identity, fiducial visibility and reprojection residual. The same measurement cannot certify the result as independent truth. |
| Metric depth | Robust fit of relative and valid metric camera-frame depths on aligned masked rays. Compare the same depth convention and occlusion support. | Distinguish sensor measurement and learned metric depth. Record intrinsics, units, viewpoint and uncertainty. Check bias across food surfaces and device conditions. |
| Calibrated stereo or device tracking | Constrained baseline or metric camera translations aligned to reconstructed camera poses | Record measured baseline/calibration, pose residuals and tracking stability. Keep sensor-access strata separate. |
| Learned food scale | Predict `log(s)` and uncertainty using permissible image, pose, partial shape and source-quality features | A prediction is an estimate. Test shift in category, style of plating, device, distance and atypical sizes. Avoid use of semantic class as a substitute for physical evidence. |

Develop reference scale labels from eligible same-dish dimension pairs `log(d_ref,m / d_scene)`. Use an uncertainty-weighted robust fit across available axes, and use `log(V_ref / V_scene)/3` only for independently supported, registered volume with appropriate closure. Track measurement repeatability and calibration error. Keep size supervision, source eligibility and validation metadata separate from inference input. Exclude or flag disagreement, unstable dishes, degenerate geometry and unsupported references. Report linear and volume errors independently. [VolETA++](https://github.com/GCVCG/VolETAPP) · [VolE](https://www.nature.com/articles/s41598-026-38756-5) · [Implicit-Scale benchmark](https://arxiv.org/abs/2602.13041) · [Size Matters](https://arxiv.org/abs/2601.20051)

## Fusion, disagreement and abstention

Compare a frozen monocular-depth estimate, authorized reference-only, sensor/depth-only, learned food head alone and fusion under the matched-input rules in the protocol. Candidate fusion is robust log-scale estimation over eligible sources, accounting for correlation. With the simple unbiased form and covariance `Σ` an initial estimate is `ẑ = (1ᵀ Σ⁻¹ z)/(1ᵀ Σ⁻¹ 1)`. Estimate reliability, dependence and bias on development data. Use a regularized fit, residual checks and validation-calibrated intervals. Inverse-variance weighting assumes independent sources. Two depths from one backbone or frame cannot count as independent corroboration. Preserve source-specific estimates even when fusion abstains.

Report error vs. qualified coverage, empirical interval coverage and width, disagreement and excessive-confidence failures by food/device. If inputs are insufficient, geometry fails, sources disagree substantially, or operation is outside validated conditions, return an estimated/unverified state or request calibration. Do not silently accept implausible size. Test missing sources and comparator eligibility separately. The project must physically verify AR placement/scale on eligible devices in the later product gate. [Calibration precedent](https://proceedings.mlr.press/v70/guo17a.html) · [Selective prediction precedent](https://proceedings.mlr.press/v97/geifman19a.html) · [Physical AR validation](https://www.mdpi.com/1424-8220/22/14/5382)

Training and all reference collection remain for authorized later stages. No error, probability, tolerance, size or policy threshold is frozen here. [H-03 and comparator design](../../07-experiments/stage-10/PROTOCOL-PROPOSAL.md)
