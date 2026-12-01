# Stage 06 verification report

**2026-12-01 · Synthetic RDLS, training and evidence foundation · Submitted for review**

The Stage 06 checkout started from verified main `0237c87b457d8c54309aab6e2d6366a13b8091b9`. PRs #153, #155, #157 and #159 were confirmed merged. The merged [unified plan](../CR-007-UNIFIED-EXECUTION-PLAN.md), [RDLS design](../../06-training/RESULT-DRIVEN-LEARNING.md) and [evolvable architecture](../../02-architecture/EVOLVABLE-ARCHITECTURE.md) were reviewed alongside the original Master and WorkStages, Stage 01 requirements/protocol, and Stage 04/05 contracts, architecture, access and evidence. [CR-008](https://github.com/Ayham823/MenuAR-AI/issues/160) governs the manual-only boundary. [PR #161](https://github.com/Ayham823/MenuAR-AI/pull/161) was reviewed as a separate three-document change, with no merge performed as part of this work.

## Recovery and scope

The initial isolated checkout was clean. No uv setup process remained. The old virtual environment pointed to a missing bundled interpreter and was preserved. A separate Python 3.12.15 environment synchronized the unchanged lockfile and passed its integrity check. The active implementation adds no external provider APIs, SDKs, credentials or automation. Synthetic controls exercise manual result metadata only.

## Traceability

| Work package | Verification |
| --- | --- |
| S06.01–03 · R-14/18/22–24 | Versioned registry, source and reference roles, manual synthetic intake, scope and rights controls, immutable storage and pre-read Locked Test rejection. |
| S06.04–05 · R-07/08/12/16/17 | Paired scalar analysis, unit normalization, missing-target masks, MAE/RMSE and matched baseline evaluation. T4 and T5 retain their planned core roles. |
| S06.06–08 · R-15/17/19/23 | Actual bounded affine fit, train and validation isolation, seeded resume, digest and compatibility checks, and pinned attempt and review reports. |
| S06.09–10 · R-02/13/18/22/23 | Local adapter replacement, canonical Stage 05 artifact boundary, end-to-end fixture, preserved baseline suite and hosted CI. |

Implementation is documented in the [foundation and diagrams](../../06-training/stage-06/FOUNDATION.md) and the [experiment and checkpoint example](../../06-training/stage-06/EXPERIMENT.md).

## Measured fixture and test evidence

The fixture uses eight training and four validation dishes, an interruption at epoch 80 and a resumed run through epoch 240. The independent manual-intake probe masks unpaired, teacher-only and unresolved-rights rows. Regression tests cover scope and origin isolation, partition leakage, safe decoding, incompatible or corrupt checkpoints, resource failure and promotion readiness. The local lock check, Ruff lint and formatting passed. All 82 tests passed in 19.794 seconds on local Windows, including the 68 preserved tests and 14 new tests. Repository verification resolved 17 relative links and found no modifications to original tests, dependency files, the AI contracts or database migrations.

| Local Windows measurement | Observed result |
| --- | --- |
| Complete fixture | 8.219 s elapsed, 55,009,280 bytes peak process working set |
| Resumed attempt | 0.812 s elapsed, 0.641 s CPU, 54,849,536 bytes peak process working set |
| Training MAE and RMSE | 3.69e-7 m and 4.32e-7 m, eight evaluated |
| Validation MAE and RMSE | 9.98e-7 m and 1.02e-6 m, four evaluated |
| Matched identity validation MAE and RMSE | 0.725 m and 0.727152 m, four evaluated |

These are single-run measurements on the synthetic affine fixture. The PR records exact-head hosted CI and resource observations for both runners. The results carry no promotion eligibility.

## Open acceptance obligations

The scalar fixture establishes software reproducibility and structural evidence only. Real acquisition and reference eligibility, calibrated metrics, external-result rights and feasibility, annotation and split review, worker isolation, final selections and applied promotion policy remain future work. Independent role-lead, human/scientific and supervisor review where applicable, archive custody, independent restoration acceptance and a separate physical/off-host backup remain open. The three platforms, eight engines, 35 stages, seven gates and Stage 16/Gate 01 decision remain intact. Stage 07 has not started.
