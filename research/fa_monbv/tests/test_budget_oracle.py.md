# Independent small-case oracle

Run `python -m pytest tests/test_budget_oracle.py` from research/fa_monbv.
Enumerate permutations of one to three unused sites on a six-site arc.
The oracle derives links and pair support directly from angular differences.
The planner receives an explicit graph and a discrete pair rule.
At every visited prefix compare all feasible first moves, returned witnesses
and the best immediate choice. Repeat for all 768 budget and visibility cases.
Additional checks cover failed anchors, zero budget, distinct patch identity,
partial search and occlusions. This finite check complements the
[recurrence argument](../src/fa_monbv/algorithms/budget.py.md).
