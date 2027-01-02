# Synthetic burger comparison

From research/fa_monbv with the lab's Python 3.12 environment in PowerShell

```powershell
$env:PYTHONPATH = "src"
python -m fa_monbv.simulation.budget_demo
python -m pytest -q
```

O (0°) and P (+20°) are registered. Cheese has been seen at O. A shot
must be within 25° of a registered site. A pair needs 30° to 60° separation,
inclusive. Orbit separation is a teaching proxy for the angle between rays.
B (−20°) can reach C (−40°). A (+40°) cannot reach C in one more shot.
Cheese is forecast visible at B and C. Two attempts allow B then C, while
three also allow A then B then C.

The immediate profile gives A, B and C scores of 90, 60 and 85. The weighted
profile uses U = Σ wᵢgᵢ − λc for geometry, scale, texture, coverage and
semantic gains. Weights sum to one. For A the calculation is
0.25×90 + 0.15×80 + 0.15×90 + 0.20×80 + 0.25×20 = 69.
The other scores are 70.5 and 73.5. Costs are zero in these examples.
All gains and visibility masks are authored assumptions.

The six policies share the starting observations, legal moves, feedback and
attempt cap. Fixed follows a preset order. Random uses uniform legal draws.
Coverage counts newly covered orbit samples. Uncertainty estimates a drop
in inverse precision using squared sines of separation angles. Greedy and
protected share utility. Protected first checks feasibility. Each policy
stops on success or exhaustion. Protected can abstain earlier. An incomplete
search interrupts a comparison so it cannot count as a failed trial.

The small replay crosses three budgets, two profiles, four outcomes and six
policies (144 runs). The second experiment adds D (+60°, score 75), starts
tomato at P, uses the immediate scores and enumerates all 16×16 visibility
mask pairs per budget. Forecasts are exact in that sweep.

| Policy | 1 shot | 2 shots | 3 shots |
| --- | ---: | ---: | ---: |
| Fixed | 0 | 96 | 144 |
| Random, seed 0 reset per case | 0 | 96 | 144 |
| Random, exact expected count | 0 | 80 | 144 |
| Coverage | 0 | 64 | 144 |
| Uncertainty | 0 | 144 | 172 |
| Greedy | 0 | 96 | 144 |
| Protected | 0 | 172 | 188 |

Each cell counts completed cases out of 256. These are synthetic controls.
They neither measure food reconstruction quality nor establish novelty.
The policies here are local teaching versions, separate from product benchmarks.

The student supplied the budget-preserving idea, prototype and comparison
fixtures. Codex assisted with refactoring, tests, documentation and local
replay. This proposal leaves PoC-01 and research level decisions with the owner.
