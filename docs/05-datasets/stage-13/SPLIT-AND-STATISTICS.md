# Split protection and statistical design

This proposal preserves H-01–H-05 and the existing comparator hierarchy for review. The independent analysis unit is the dish or inseparable dish family. Food, device, operator, batch and session effects are potential sources of dependence or shift. Freeze the actual estimands, endpoints, minimum effects, uncertainty and failure policy after an authorized feasibility study. [Stage 01 research protocol](../../00-project/stage-01/01.04-EXPERIMENTAL-PROTOCOL.md) · [Stage 10 comparators](../../07-experiments/stage-10/PROTOCOL-PROPOSAL.md)

## Grouping and partitions

1. Build a group graph before assignment. Connect views, derivative images, states, recipes/batches that share prepared food or create a recognizable leakage path, real/synthetic derivatives of a source scan, scenes sharing a source asset/variant, metadata joins, and equivalent external IDs. Use connected components as inseparable groups. Log conservative grouping decisions where identity is unclear.
2. Generate candidates with seeded, versioned group allocation constrained by target food, device, operator and capture strata. Record deviations from desired balance. Distinguish new devices within covered foods, unseen foods within covered devices, and both unseen. If food/device are confounded, report the compounded domain and limit inference. Maintain the real-food confirmatory stratum separately from synthetic reference/development.
3. Compare exact digests, metadata/time series and perceptual/geometry duplicates, including crops, resizes, render textures and mirrored public subsets. Inspect ambiguous near-duplicates. Check upstream train/validation/test and pretrained-model disclosure. Unknown overlap cannot support an independent confirmatory claim. Use a separate exploratory label or hold the group. Validate claims without uploading restricted material to third parties.
4. Record canonical partition names `train`, `validation`, `locked_test` with immutable revision and manifest digest. Train fits parameters, normalizers, error models and sampling rules. Validation selects thresholds, comparators, weights and stopping rules. Locked Test is held by a named independent custodian, in a separate scope and storage with independent keys, deny-by-default access and audited jobs. All images, scans, annotations, metrics and references inherit partition lineage. This draft allocates no actual records.
5. Freeze a signed protocol, group/manifest hashes, refs and approvals before one confirmatory opening. Keep identities, candidate images and per-case feedback unavailable to tuning staff. The custodian executes or authorizes only the scoped frozen scorer and releases approved outputs. Revoke access after evaluation, log deviations, and require independent review before any later exploratory reuse or newly locked preregistration. A failed locked run requires disposition. Any later rerun is separately approved and reported. [Requirements](../../00-project/stage-01/01.02-REQUIREMENTS.md) · [Evidence contract](../../../ai/contracts/evidence.py)

## Paired estimands and analysis

| Hypothesis | Planning endpoint and controls |
| --- | --- |
| H-01 | Paired dish-level geometry error under common accepted-image budgets. Predeclare one primary comparator and common independently qualified surface; freeze reconstruction, conditions and budget. Also report quality under common attempts and time, incomplete state, and secondary error/coverage. |
| H-02 | Paired effect of the scale-head ablation on independently measured dimension MAE at common conditions. Track volume/geometry and changes in completion or fallback separately. |
| H-03 | Paired scale or fusion versus feasible source-specific and learned baselines within matching input strata. Report linear and volumetric error, coverage vs risk, disagreement and abstentions. Compare common-evaluable pairs and keep all eligible cases in coverage/failure accounting. |
| H-04 | Joint criterion. First establish noninferiority for common-evidence completion on a preregistered paired margin, then assess effort savings under the same caps. Report time/attempts to successful evidence target, false completions, retakes and incomplete sessions. Budget exhaustion is a prespecified censoring or failure event, not a success with low cost. |
| H-05 | Held-out food and device generalization, including joint shift. Default to exploratory subgroup interval estimates until a feasible powered design and margin are reviewed. Record stratum sizes, missingness and calibration/failure. |

Keep fixed, random, coverage, uncertainty, simple learned and qualified literature baselines under shared observations, candidates and caps. Report retrospective selection separately from prospective or prefix-only replay and retain the full source-stream acquisition cost. Use frozen seeds, metrics, match rules, evidence requirements, multiplicity corrections, and exception criteria. Summarize repeated outcomes within each dish or use a prespecified hierarchical model with dish clusters and named device/operator and batch blocks. Use paired group bootstrap intervals or a prespecified paired test when assumptions are credible. If dishes share a higher-level dependence block, resample or model that block. Report failure, uncertainty and negative outcomes, not just complete cases.

Track baseline screening, missing reference, absent view, technical failure and deliberate abstention as separate statuses. Predeclare success denominator from enrolled eligible groups, complete-pair estimation, conservative bounds or sensitivity to missing-not-at-random, and any justified imputation in secondary analysis. Do not impute missing truths or use final results to exclude dishes. Define physical comparability criteria before outcome review. Predeclare one confirmatory endpoint/comparator where feasible. Otherwise use a reviewed hierarchical order or family-wise adjustment (e.g., Holm), with sensitivity and subgroup analyses identified as such.

## Illustrative sample-size scenarios for review

For a paired continuous difference, the normal approximation with two-sided alpha 0.05 and power 0.80 is `n = ceil((1.960 + 0.842)^2 / d^2)`, where `d = minimum difference / SD of paired dish differences`. Counts below are independent evaluable groups per comparison. With an assumed 15% planning loss before a comparable pair can be obtained, divide by 0.85 and round up. Technical failures still belong in the study's coverage/failure endpoints.

| Illustrative standardized effect | Evaluable paired groups | Groups to plan at 15% loss |
| --- | ---: | ---: |
| 0.30 | 88 | 104 |
| 0.45 | 39 | 46 |
| 0.60 | 22 | 26 |
| 0.45 with two-sided alpha 0.01 sensitivity | 58 | 69 |

A precision scenario for a binary completion rate near 0.80 gives approximately 62 evaluable independent groups for a 95% half-width of 0.10 and 110 for 0.075 under a simple normal approximation. Verify using a Wilson or simulation-based interval. For paired H-04 completion with an assumed 0.10 noninferiority margin, true difference zero, discordance 0.20, one-sided alpha 0.025 and power 0.80, a rough normal approximation gives 158 pairs before losses. The actual jointly powered completion-and-effort design must use pilot discordance, censoring and paired effort distributions. A margin needs practical justification by reviewers and these examples do not set one.

Plan a later authorized development pilot to estimate paired variance, repeatability, eligible fraction, discordance, operator/device/batch effects, missingness and resource spread. Use independent development groups, with measurement uncertainty propagated into endpoint sensitivity. Simulate plausible heavy tails, intracluster dependence and non-evaluable cases. Report sensitivity across assumptions rather than adopting a universal target. Final selection and thresholds require later review before Locked Test and the applicable WorkStages gates.
