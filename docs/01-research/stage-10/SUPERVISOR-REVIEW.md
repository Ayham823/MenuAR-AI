# Stage 10 supervisor review package

**Review copy · v0.2 · approval pending**

Review the proposed T4 food-aware view utility and T5 evidence-aware metric scale comparisons before the next authorized stage. The main question is whether the outcomes can be distinguished from the closest existing methods and evaluated under a feasible independent-reference protocol. [Closest research](RESEARCH-GAP.md) · [CR-013](https://github.com/Ayham823/MenuAR-AI/issues/170)

## Reading order

1. Check the [search and screening record](SEARCH-METHODOLOGY.md), [bibliography](BIBLIOGRAPHY.md) and [comparison matrix](LITERATURE-MATRIX.md) for missing closest work, acquisition categories, source and benchmark conditions, and the Stage 03 screening decisions.
2. Review the [FA-MONBV formulation](../../03-algorithms/stage-10/FA-MONBV.md), [learned metric scale formulation](../../03-algorithms/stage-10/LEARNED-METRIC-SCALE.md) and [comparator proposal](../../07-experiments/stage-10/PROTOCOL-PROPOSAL.md).
3. Check [feasibility and obligations](FEASIBILITY.md), the [24-requirement crosswalk](../../00-project/stage-10/REQUIREMENTS-CROSSWALK.md) and [verification](../../00-project/stage-10/VERIFICATION.md).

## Decisions for review

| Review question | Evidence or disposition needed |
| --- | --- |
| Does the gap fully account for GoCARB, goFOOD, Dehais et al., Hassannejad et al., VolETA++ and learned/task-specific NBV? | Confirm fixed-angle guidance, streaming fixed targets, retrospective subset selection and prospective adaptation are distinct evidence cases. Record missing precedents and permissible provisional contribution language. |
| Which strong comparator can be adapted fairly? | Decide whether GenNBV, Bayesian NBV or GO-PRE can run with equal observable evidence and feasible actions. Record version, rights, fidelity, budget and reason for any exclusion. Approve a documented fallback and the resulting claim limit if no strong arm qualifies. |
| Can the design attribute effects to food specialization and the five gain targets? | Review the fixed food baseline, stream versus offline capture budgets, matched scalar or coverage learner, cost ablation and same-policy stop comparison. Check that held-out views and reference geometry remain unavailable before capture. |
| Which independently referenceable metric and comparator should anchor each core experiment? | Select a defensible unit/axis, reference method and pilot. Decide the confirmatory family, budget and analysis plan later from measured feasibility. |
| Can the label protocol separate runtime inputs from independent scoring while covering food and device shifts? | Name reference lead and Locked Test custodian and review physical-measurement repeatability, disputed labels, pairing, rights and group splits. |
| Should T6–T8 or FAAR/RDLS ablations proceed when core evidence is ready? | Record feasibility, rights, independent evaluation and explicit prioritization. Preserve T1–T3 as studies. |
| Who can attest to scientific independence, reproducibility and archival obligations? | Record role assignments and independent reviewers. Track archive custody, human restore witness, separate physical/off-host copy and restoration acceptance separately. |

Record reviewer name and role, date, reviewed commit, disposition, evidence links, required corrections and unresolved decisions in the review record. Owner authorization and AI-assisted technical checks are already recorded. Independent peer, security, academic, archive and supervisor decisions remain pending where applicable. Stage 11 requires separate authorization.
