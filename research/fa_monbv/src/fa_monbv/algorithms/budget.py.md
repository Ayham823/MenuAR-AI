# Budget-aware next photo

This is a synthetic extension of [the PoC-01 cheese example](poc01.py). It can
track several patches, each with its own set of valid pairs. The input must
describe the **same physical patch** across views. Two cheese labels on
different points do not establish triangulation.

## Decision

Let A be attempted sites, R registered sites, O[p] observed sites of patch p,
F[p] its frozen visibility forecast, and b the remaining number of attempts.
For a set X of hypothetical new shots, define

- V[p, X] = O[p] ∪ (F[p] ∩ X)
- L(X) = allowed(A ∪ X, R ∪ X), a subset of unused sites
- done(X) holds if every p has distinct a, c in V[p, X] satisfying pair(p, a, c).

The finite recurrence is

    possible(X) = done(X) or
                  (|X| < b and any(possible(X ∪ {v}) for v in L(X)))

For an unfinished prefix with b > 0, pick the largest immediate utility among
v in L(∅) for which possible({v}) holds. Ties follow the declared site order.
A path is one example of a completion. It need not be shortest or maximize
total utility. After **one** shot, call State.advance with actual registration
and sightings, then replan. Failed registration still consumes an attempt.

## Why the search works

At zero remaining slots only a completed state succeeds. Otherwise any
successful continuation either ends now or starts with a legal unused site.
The recursive step tries those sites until one succeeds. Induction on the
remaining slots proves both directions. The outer loop checks every legal
first move, so its maximum is optimal for the stated immediate objective.

This argument assumes fixed forecasts, successful hypothetical registrations,
and deterministic rules that depend on sets, independent of capture order.
It does not cover a last-camera travel constraint, moving food or forecast
errors. The state key would need to change for order-dependent rules.

With n unused sites the cache considers at most Σ C(n, i) subsets for
1 ≤ i ≤ min(n, b). Each can examine n moves and all pairs per patch.
Stored keys and suffixes use up to O(b) sites per state. The search is
exponential in the worst case. A horizon over 32 or exhaustion of the
20,000-state default yields inconclusive with no selection. Partial paths
cannot certify an optimum. Missing forecasts or scores also yield
inconclusive. An exhausted complete search can report infeasible.

See the [simulation](../simulation/budget_demo.py.md) and
[permutation oracle](../../../tests/test_budget_oracle.py.md) for worked checks.
