# Budget planner regression checks

Run `python -m pytest tests/test_budget.py` from research/fa_monbv.
Compare the fixed L/R pair with PoC-01 over budgets 0–3. Check cost,
tie order, missing inputs, failed registration, occlusion and replanning.
Repeat all six policies on the [authored cases](../src/fa_monbv/simulation/budget_demo.py.md).
The tests distinguish incomplete evidence from a proven dead end.
