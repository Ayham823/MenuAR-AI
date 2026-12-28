"""FA-MONBV NBV-00 mathematical validation tests."""

from itertools import product

import numpy as np
import pytest

from fa_monbv.mathematics.coverage import (
    coverage,
    new_information,
    reference_gain,
    update_observed,
)

from fa_monbv.algorithms.selection import (
    expected_gain,
    select_best_view,
    select_best_view_numpy,
)

from fa_monbv.evaluation.metrics import (
    regret,
    mean_squared_error,
)


# ============================================================
# 1. Coverage Tests
# ============================================================

def test_initial_coverage():

    observed = np.zeros(100, dtype=bool)

    assert coverage(observed) == 0.0


def test_complete_coverage():

    observed = np.ones(100, dtype=bool)

    assert coverage(observed) == 1.0


def test_partial_coverage():

    observed = np.zeros(100, dtype=bool)
    observed[:40] = True

    assert coverage(observed) == pytest.approx(0.40)


def test_weighted_coverage():

    observed = np.array([False, False, True])

    weights = np.array([10.0, 30.0, 60.0])

    result = coverage(observed, weights)

    assert result == pytest.approx(0.60)


def test_weight_scale_invariance():

    observed = np.array([True, False, True])

    weights = np.array([2.0, 3.0, 5.0])

    original = coverage(observed, weights)

    scaled = coverage(observed, weights * 1000)

    assert original == pytest.approx(scaled)


# ============================================================
# 2. New Information Tests
# ============================================================

def test_new_information():

    observed = np.array([
        True, True, False, False
    ])

    visible = np.array([
        False, True, True, False
    ])

    expected = np.array([
        False, False, True, False
    ])

    result = new_information(observed, visible)

    np.testing.assert_array_equal(result, expected)


def test_no_new_information():

    observed = np.ones(10, dtype=bool)

    visible = np.ones(10, dtype=bool)

    result = new_information(observed, visible)

    assert not np.any(result)


def test_all_information_is_new():

    observed = np.zeros(10, dtype=bool)

    visible = np.ones(10, dtype=bool)

    result = new_information(observed, visible)

    assert np.all(result)


# ============================================================
# 3. Reference Gain Tests
# ============================================================

def test_reference_gain():

    observed = np.array([
        True, True, False, False
    ])

    visible = np.array([
        False, True, True, False
    ])

    gain = reference_gain(observed, visible)

    assert gain == pytest.approx(0.25)


def test_zero_gain_for_repeated_view():

    observed = np.array([
        True, False, True, False
    ])

    gain = reference_gain(observed, observed)

    assert gain == 0.0


def test_maximum_possible_gain():

    observed = np.zeros(100, dtype=bool)

    visible = np.ones(100, dtype=bool)

    gain = reference_gain(observed, visible)

    assert gain == 1.0


def test_weighted_reference_gain():

    observed = np.array([True, False, False])

    visible = np.array([True, True, False])

    weights = np.array([10.0, 30.0, 60.0])

    gain = reference_gain(
        observed,
        visible,
        weights,
    )

    assert gain == pytest.approx(0.30)


# ============================================================
# 4. Observation State Tests
# ============================================================

def test_update_observed():

    observed = np.array([
        True, False, False, True
    ])

    visible = np.array([
        False, True, False, True
    ])

    expected = np.array([
        True, True, False, True
    ])

    result = update_observed(observed, visible)

    np.testing.assert_array_equal(result, expected)


def test_inputs_remain_unchanged():

    observed = np.array([True, False, False])

    visible = np.array([False, True, False])

    original_observed = observed.copy()
    original_visible = visible.copy()

    updated = update_observed(observed, visible)

    np.testing.assert_array_equal(
        observed,
        original_observed,
    )

    np.testing.assert_array_equal(
        visible,
        original_visible,
    )

    assert not np.shares_memory(updated, observed)
    assert not np.shares_memory(updated, visible)


# ============================================================
# 5. Mathematical Property Tests
# ============================================================

def test_coverage_gain_identity():

    observed = np.array([
        True, True, False, False, False
    ])

    visible = np.array([
        False, True, True, True, False
    ])

    before = coverage(observed)

    gain = reference_gain(observed, visible)

    updated = update_observed(observed, visible)

    after = coverage(updated)

    # C(S union v) = C(S) + G(S,v)

    assert after == pytest.approx(before + gain)


def test_coverage_monotonicity():

    observed = np.array([True, False, False])

    visible = np.array([False, True, False])

    updated = update_observed(observed, visible)

    assert coverage(updated) >= coverage(observed)


def test_diminishing_returns():

    small_state = np.array([
        True, False, False, False
    ])

    large_state = np.array([
        True, True, False, False
    ])

    visible = np.array([
        False, True, True, False
    ])

    gain_small = reference_gain(
        small_state,
        visible,
    )

    gain_large = reference_gain(
        large_state,
        visible,
    )

    # Diminishing marginal returns

    assert gain_small == pytest.approx(0.50)
    assert gain_large == pytest.approx(0.25)

    assert gain_small >= gain_large


# ============================================================
# 6. Expected Gain Tests
# ============================================================

def test_expected_gain():

    gains = np.array([0.30, 0.22])

    probabilities = np.array([0.50, 0.95])

    result = expected_gain(gains, probabilities)

    expected = np.array([0.15, 0.209])

    np.testing.assert_allclose(result, expected)


def test_zero_success_probability():

    gains = np.array([0.4, 0.7])

    probabilities = np.array([0.0, 0.0])

    result = expected_gain(gains, probabilities)

    np.testing.assert_allclose(result, [0.0, 0.0])


def test_certain_success():

    gains = np.array([0.4, 0.7])

    probabilities = np.array([1.0, 1.0])

    result = expected_gain(gains, probabilities)

    np.testing.assert_allclose(result, gains)


# ============================================================
# 7. View Selection Tests
# ============================================================

def test_best_view_selection():

    gains = np.array([0.15, 0.42, 0.78, 0.30])

    assert select_best_view(gains) == 2

    assert select_best_view_numpy(gains) == 2


def test_first_candidate_is_best():

    gains = np.array([0.9, 0.3, 0.1])

    assert select_best_view(gains) == 0


def test_last_candidate_is_best():

    gains = np.array([0.1, 0.2, 0.9])

    assert select_best_view(gains) == 2


def test_tie_breaking():

    gains = np.array([0.2, 0.8, 0.8])

    assert select_best_view(gains) == 1

    assert select_best_view_numpy(gains) == 1


def test_single_candidate():

    gains = np.array([0.75])

    assert select_best_view(gains) == 0


def test_all_zero_gains():

    gains = np.zeros(5)

    assert select_best_view(gains) == 0

    assert select_best_view_numpy(gains) == 0


# ============================================================
# 8. Evaluation Metrics Tests
# ============================================================

def test_regret():

    gains = np.array([0.04, 0.12, 0.16])

    result = regret(gains, selected_index=1)

    assert result == pytest.approx(0.04)


def test_zero_regret():

    gains = np.array([0.04, 0.12, 0.16])

    result = regret(gains, selected_index=2)

    assert result == pytest.approx(0.0)


def test_mean_squared_error():

    predicted = np.array([0.06, 0.15, 0.13])

    reference = np.array([0.04, 0.12, 0.16])

    result = mean_squared_error(
        predicted,
        reference,
    )

    assert result == pytest.approx(0.0022 / 3)


def test_perfect_prediction():

    gains = np.array([0.1, 0.2, 0.3])

    result = mean_squared_error(gains, gains)

    assert result == 0.0


# ============================================================
# 9. Invalid Input Tests
# ============================================================

def test_empty_mask():

    with pytest.raises(ValueError):
        coverage(np.array([], dtype=bool))


def test_invalid_mask_type():

    with pytest.raises(TypeError):
        coverage(np.array([1, 0, 1]))


def test_invalid_mask_dimensions():

    with pytest.raises(ValueError):
        coverage(np.ones((2, 2), dtype=bool))


def test_different_mask_sizes():

    observed = np.zeros(10, dtype=bool)
    visible = np.ones(20, dtype=bool)

    with pytest.raises(ValueError):
        reference_gain(observed, visible)


@pytest.mark.parametrize(
    "invalid_weight",
    [0.0, -1.0, np.nan, np.inf],
)
def test_invalid_weights(invalid_weight):

    observed = np.array([True, False])

    weights = np.array([1.0, invalid_weight])

    with pytest.raises(ValueError):
        coverage(observed, weights)


@pytest.mark.parametrize(
    "invalid_gain",
    [-0.1, 1.1, np.nan, np.inf],
)
def test_invalid_gain_values(invalid_gain):

    gains = np.array([0.2, invalid_gain])

    with pytest.raises(ValueError):
        select_best_view(gains)


def test_empty_candidates():

    with pytest.raises(ValueError):
        select_best_view(np.array([]))


def test_invalid_success_probability():

    gains = np.array([0.25])

    probabilities = np.array([1.2])

    with pytest.raises(ValueError):
        expected_gain(gains, probabilities)


def test_invalid_selected_index():

    gains = np.array([0.1, 0.2])

    with pytest.raises(IndexError):
        regret(gains, selected_index=5)


def test_mismatched_predictions():

    with pytest.raises(ValueError):
        mean_squared_error(
            np.array([0.2, 0.3]),
            np.array([0.2]),
        )


# ============================================================
# 10. Exhaustive Mathematical Verification
# ============================================================

@pytest.mark.parametrize("weighted", [False, True])
def test_exhaustive_small_surface(weighted):

    n = 4

    weights = (
        np.array([1.0, 2.0, 3.0, 4.0])
        if weighted
        else None
    )

    masks = [
        np.array(bits, dtype=bool)
        for bits in product([False, True], repeat=n)
    ]

    area = (
        weights
        if weights is not None
        else np.ones(n)
    )

    total_area = sum(float(x) for x in area)

    for observed in masks:

        for visible in masks:

            before = coverage(observed, weights)

            gain = reference_gain(
                observed,
                visible,
                weights,
            )

            updated = update_observed(
                observed,
                visible,
            )

            after = coverage(updated, weights)

            # Independent reference calculation

            observed_set = {
                i for i in range(n)
                if observed[i]
            }

            visible_set = {
                i for i in range(n)
                if visible[i]
            }

            new_set = visible_set - observed_set

            union_set = visible_set | observed_set

            expected_gain_value = (
                sum(float(area[i]) for i in new_set)
                / total_area
            )

            expected_coverage = (
                sum(float(area[i]) for i in union_set)
                / total_area
            )

            # CORE MATHEMATICAL PROPERTIES

            assert 0.0 <= before <= 1.0

            assert 0.0 <= after <= 1.0

            assert gain >= 0.0

            assert gain <= 1.0 - before + 1e-12

            assert after >= before - 1e-12

            assert gain == pytest.approx(
                expected_gain_value
            )

            assert after == pytest.approx(
                expected_coverage
            )

            assert after == pytest.approx(
                before + gain
            )

            repeated_gain = reference_gain(
                updated,
                visible,
                weights,
            )

            assert repeated_gain == pytest.approx(0.0)


# ============================================================
# 11. Reproducible Randomized Verification
# ============================================================

def test_randomized_selection_equivalence():

    rng = np.random.default_rng(42)

    for _ in range(1000):

        size = int(rng.integers(1, 500))

        gains = rng.random(size)

        manual = select_best_view(gains)

        numpy_result = select_best_view_numpy(gains)

        assert manual == numpy_result


def test_randomized_coverage_properties():

    rng = np.random.default_rng(42)

    for _ in range(500):

        observed = rng.random(1000) < 0.5

        visible = rng.random(1000) < 0.4

        weights = rng.uniform(0.1, 10.0, 1000)

        before = coverage(observed, weights)

        gain = reference_gain(
            observed,
            visible,
            weights,
        )

        updated = update_observed(
            observed,
            visible,
        )

        after = coverage(updated, weights)

        assert after == pytest.approx(before + gain)

        assert gain >= 0

        assert gain <= 1 - before + 1e-12

        assert after >= before - 1e-12


# ============================================================
# 12. D0 Integration and Regression Test
# ============================================================

def test_nbv00_d0_regression():

    observed = np.zeros(1000, dtype=bool)
    observed[:400] = True

    views = []

    for repeated, new_count in [
        (260, 40),
        (230, 120),
        (120, 160),
    ]:

        visible = np.zeros(1000, dtype=bool)

        visible[:repeated] = True

        visible[400:400 + new_count] = True

        views.append(visible)

    predicted = np.array([0.06, 0.15, 0.13])

    selected = select_best_view(predicted)

    reference = np.array([
        reference_gain(observed, view)
        for view in views
    ])

    updated = update_observed(
        observed,
        views[selected],
    )

    assert coverage(observed) == pytest.approx(0.40)

    np.testing.assert_allclose(
        reference,
        [0.04, 0.12, 0.16],
    )

    assert selected == 1

    assert int(np.argmax(reference)) == 2

    assert coverage(updated) == pytest.approx(0.52)

    assert regret(
        reference,
        selected,
    ) == pytest.approx(0.04)

    assert mean_squared_error(
        predicted,
        reference,
    ) == pytest.approx(0.0022 / 3)