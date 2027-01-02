"""Regression cases for the budget planner and the synthetic teaching comparison."""

import pytest
from fa_monbv.algorithms.budget import State, plan
from fa_monbv.algorithms.poc01 import cheese_demo
from fa_monbv.simulation import budget_demo as demo

CHEESE = {"cheese": demo.PRIOR["cheese"]}


@pytest.mark.parametrize("budget", range(4))
def test_fixed_pair_matches_poc01(budget):
    original = cheese_demo(budget)
    result = plan(
        State(frozenset(), frozenset(), {"cheese": frozenset()}, budget),
        sites=tuple(original["utility"]),
        forecast={"cheese": frozenset("LR")},
        allowed=lambda used, registered: original["utility"].keys() - used,
        pair=lambda patch, a, b: {a, b} == {"L", "R"},
        utility=original["utility"],
    )
    assert result["choice"] == original["choice"]
    assert set(result["paths"]) == {site for site, slack in original["after"].items() if slack >= 0}


def test_budget_changes_first_move():
    paths = [
        demo.replay("protected", demo.initial(n), CHEESE, demo.INSTANT)["path"] for n in (1, 2, 3)
    ]
    assert paths == [[], ["B", "C"], ["A", "B", "C"]]
    assert demo.replay("greedy", demo.initial(2), CHEESE, demo.INSTANT)["path"] == ["A", "B"]


def test_scoring_and_cost():
    assert {s: demo.weighted_score(g) for s, g in demo.GAINS.items()} == {
        "A": 69,
        "B": 70.5,
        "C": 73.5,
    }
    assert demo.weighted_score(demo.GAINS["A"], cost=10) == 59
    for weights in ((-1, 1, 1, 0, 0), (0, 0, 0, 0, 0), (1, 0), (1, 0, 0, 0, float("nan"))):
        with pytest.raises(ValueError):
            demo.weighted_score(demo.GAINS["A"], weights)


def test_same_prefix_different_feedback():
    weighted = {site: demo.weighted_score(gains) for site, gains in demo.GAINS.items()}
    cases = demo.compare_cases({"instant": demo.INSTANT, "weighted": weighted})
    assert len(cases) == 24
    for case, methods in cases.items():
        assert set(methods) == set(demo.METHODS)
        for run in methods.values():
            assert len(run["path"]) + run["left"] == int(case[0])
            used = set(demo.BASE)
            for site in run["path"]:
                assert site in demo.links(demo.SITES)(used, used - set(run["failed"]))
                used.add(site)

    normal = cases["2-instant-normal"]
    assert normal["random"]["expected"] == 0.25
    assert normal["protected"]["ok"]
    hidden = cases["2-instant-hidden"]["protected"]
    assert hidden["path"] == normal["protected"]["path"] == ["B", "C"]
    assert not hidden["ok"]
    broken = cases["2-instant-broken"]["protected"]
    assert broken["path"] == broken["failed"] == ["B"]
    assert broken["left"] == 1 and not broken["ok"]
    assert not cases["2-instant-both"]["protected"]["ok"]
    assert cases["3-instant-both"]["protected"]["ok"]


def test_all_six_policies_against_saved_counts():
    summary, rows = demo.compare_masks()
    assert len(rows) == 768
    assert [row["random_mean"] for row in summary] == [0, 80, 144]
    expected = {
        "fixed": [0, 96, 144],
        "random": [0, 96, 144],
        "coverage": [0, 64, 144],
        "uncertainty": [0, 144, 172],
        "greedy": [0, 96, 144],
        "protected": [0, 172, 188],
    }
    for method, counts in expected.items():
        assert [row["counts"][method] for row in summary] == counts
    for row in rows:
        runs = row["runs"]
        assert runs["protected"]["ok"] == any(run["ok"] for run in runs.values())


def test_ties_follow_site_order_even_with_negative_scores():
    decision = demo.decide(demo.initial(3), CHEESE, {"B": -1, "A": -1})
    assert decision["choice"] == "A"
    assert len(decision["paths"]) == 2


def test_missing_input_is_distinct_from_infeasibility():
    for forecast, scores in (
        (None, demo.INSTANT),
        ({}, demo.INSTANT),
        (CHEESE, {"B": 60}),
        (CHEESE, dict(A=90, B=float("nan"))),
    ):
        result = demo.decide(demo.initial(2), forecast, scores)
        assert result["status"] == "inconclusive"
        assert result["choice"] is None


def test_incomplete_inputs_cannot_be_counted_as_failed_trials():
    with pytest.raises(ValueError, match="Missing patch visibility forecast"):
        demo.replay("protected", demo.initial(2), {}, demo.INSTANT)


def test_invalid_feedback_and_illegal_actions():
    state = demo.initial(2)
    with pytest.raises(ValueError):
        state.advance("A", False, ["cheese"])
    with pytest.raises(ValueError):
        state.advance("O", True, [])
    with pytest.raises(ValueError):
        State(demo.BASE, demo.BASE, {"cheese": {"B"}}, 1)
    with pytest.raises(ValueError):
        plan(
            state,
            sites=demo.SITES,
            forecast=CHEESE,
            allowed=lambda *_: demo.BASE,
            pair=demo.pair,
            utility=demo.INSTANT,
        )


def test_horizon_bound_and_unknown_targets():
    sites = tuple(str(i) for i in range(33))
    for observed in ({}, {"cheese": frozenset()}):
        result = plan(
            State(frozenset(), frozenset(), observed, 33),
            sites=sites,
            forecast={"cheese": frozenset(sites)},
            allowed=lambda *_: sites,
            pair=demo.pair,
            utility=dict.fromkeys(sites, 1),
        )
        assert result["status"] == "inconclusive"
        assert result["choice"] is None
