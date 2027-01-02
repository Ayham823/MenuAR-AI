"""Small independent permutation oracle for the two-patch budget experiment."""

import unittest
from collections import Counter
from itertools import combinations, permutations, product

from fa_monbv.algorithms.budget import State, plan

# Angles are teaching parameters. Distinct synthetic sites occupy a 100-degree arc.
ANGLES = {"origin": 0, "first": 20, "west": -40, "left": -20, "right": 40, "east": 60}
SITES = tuple(ANGLES)
START = frozenset(("origin", "first"))
UNUSED = SITES[2:]
SEEN = {"cheese": frozenset({"origin"}), "tomato": frozenset({"first"})}
SCORES = {"west": 85.0, "left": 60.0, "right": 90.0, "east": 75.0}
MASKS = tuple(
    frozenset(subset) for count in range(len(UNUSED) + 1) for subset in combinations(UNUSED, count)
)


def reachable_sites(attempted, registered):
    """An explicit connectivity graph for the solver, independent of the oracle."""
    anchors = {"west": "left", "left": "origin", "right": "first", "east": "right"}
    return [v for v, anchor in anchors.items() if v not in attempted and anchor in registered]


def pair(patch, a, b):
    # With these 20-degree sites, these are the only supported distances.
    return abs(ANGLES[a] - ANGLES[b]) in (40, 60)


def legal_sequences(budget):
    """Exhaust all lengths, using the angle rule directly, with no planner callbacks."""
    for count in range(1, budget + 1):
        for path in permutations(UNUSED, count):
            prefix = set(START)
            for candidate in path:
                if min(abs(ANGLES[candidate] - ANGLES[v]) for v in prefix) > 25:
                    break
                prefix.add(candidate)
            else:
                yield path


LEGAL = {n: tuple(legal_sequences(n)) for n in (1, 2, 3)}


def covered(path, masks):
    for patch, initial in SEEN.items():
        visible = initial | (set(path) & masks[patch])
        if not any(30 <= abs(ANGLES[a] - ANGLES[b]) <= 60 for a, b in combinations(visible, 2)):
            return False
    return True


def greedy_path(budget):
    """Direct unprotected control with identical initial cameras, budget and scores."""
    prefix = ()
    for _ in range(budget):
        next_sites = [path[-1] for path in LEGAL[budget] if path[:-1] == prefix]
        prefix += (max(next_sites, key=SCORES.__getitem__),)
    return prefix


def plan_from_prefix(state, masks, **options):
    legal = reachable_sites(state.attempted, state.registered)
    return plan(
        state,
        sites=SITES,
        forecast={key: ids - state.attempted for key, ids in masks.items()},
        allowed=reachable_sites,
        pair=pair,
        utility={v: SCORES[v] for v in legal},
        **options,
    )


class PermutationOracle(unittest.TestCase):
    def check_closed_loop(self, budget, masks):
        # Re-observe and replan after each decision, never just follow a stored witness.
        path = ()
        while True:
            attempted = START.union(path)
            seen = {k: initial | (attempted & masks[k]) for k, initial in SEEN.items()}
            result = plan_from_prefix(State(attempted, attempted, seen, budget - len(path)), masks)
            if covered(path, masks):
                self.assertEqual(result["status"], "complete")
                self.assertIsNone(result["choice"])
                return True

            suffixes = {
                seq[len(path) :]
                for seq in LEGAL[budget]
                if len(seq) > len(path) and seq[: len(path)] == path and covered(seq, masks)
            }
            first = {suffix[0] for suffix in suffixes}
            self.assertEqual(set(result["paths"]), first)
            for v, witness in result["paths"].items():
                self.assertEqual(witness[0], v)
                self.assertIn(tuple(witness), suffixes)
            if not first:
                self.assertEqual(result["status"], "infeasible")
                self.assertIsNone(result["choice"])
                return False

            self.assertEqual(result["status"], "ready")
            self.assertEqual(result["choice"], max(first, key=SCORES.__getitem__))
            path += (result["choice"],)
            self.assertLessEqual(len(path), budget)

    def test_768_states_all_choices_witnesses_and_closed_loop(self):
        counts = Counter()
        for budget in (1, 2, 3):
            control = greedy_path(budget)
            for cheese, tomato in product(MASKS, repeat=2):
                with self.subTest(budget=budget, cheese=cheese, tomato=tomato):
                    masks = {"cheese": cheese, "tomato": tomato}
                    possible = any(covered(p, masks) for p in LEGAL[budget])
                    completed = self.check_closed_loop(budget, masks)
                    self.assertEqual(completed, possible)
                    counts["cases"] += 1
                    counts["protected", budget] += completed
                    counts["greedy", budget] += covered(control, masks)
        self.assertEqual(counts["cases"], 768)
        self.assertEqual([counts["protected", b] for b in (1, 2, 3)], [0, 172, 188])
        self.assertEqual([counts["greedy", b] for b in (1, 2, 3)], [0, 96, 144])

    def test_failed_bridge_cannot_anchor_a_future_photo(self):
        masks = {"cheese": frozenset({"left", "west"})}
        observed = {"cheese": frozenset({"origin"})}
        before = plan_from_prefix(State(START, START, observed, 2), masks)
        self.assertEqual(before["choice"], "left")
        taken = START | {"left"}
        failed = plan_from_prefix(State(taken, START, observed, 1), masks)
        self.assertEqual(failed["status"], "infeasible")
        self.assertIsNone(failed["choice"])
        # A registered but occluded bridge can still anchor the next camera.
        hidden = plan_from_prefix(State(taken, taken, observed, 1), masks)
        self.assertEqual(hidden["choice"], "west")

    def test_support_at_zero_budget_is_checked_before_stopping(self):
        taken = START | {"right"}
        masks = {"cheese": frozenset()}
        for sites, expected in (({"origin"}, "infeasible"), ({"origin", "right"}, "complete")):
            with self.subTest(expected=expected):
                result = plan_from_prefix(
                    State(taken, taken, {"cheese": frozenset(sites)}, 0), masks
                )
                self.assertEqual(result["status"], expected)
                self.assertIsNone(result["choice"])

    def test_two_patches_cannot_pool_single_sightings(self):
        # Both sites are registered, yet neither patch has an adequate pair.
        taken = START | {"right"}
        observed = {"cheese": frozenset({"origin"}), "tomato": frozenset({"right"})}
        result = plan_from_prefix(
            State(taken, taken, observed, 1), {k: frozenset() for k in observed}
        )
        self.assertEqual(result["status"], "infeasible")
        self.assertIsNone(result["choice"])

    def test_partial_first_move_search_abstains(self):
        # Left gives support immediately. A one-state cap leaves right unexamined.
        state = State(START, START, {"cheese": frozenset({"first"})}, 1)
        masks = {"cheese": frozenset({"left", "right"})}
        self.assertEqual(plan_from_prefix(state, masks)["choice"], "left")
        truncated = plan_from_prefix(state, masks, limit=1)
        self.assertEqual(truncated["status"], "inconclusive")
        self.assertIsNone(truncated["choice"])

    def test_observed_occlusion_overrides_previous_forecast(self):
        # The right photo was registered but did not observe the expected patch.
        state = State(START, START, {"cheese": frozenset({"origin"})}, 2)
        after = state.advance("right", True, ())
        self.assertEqual(after.remaining, 1)
        result = plan(
            after,
            sites=SITES,
            forecast={"cheese": frozenset({"right"})},
            allowed=reachable_sites,
            pair=pair,
            utility=SCORES,
        )
        self.assertEqual(result["status"], "infeasible")
        self.assertIsNone(result["choice"])
