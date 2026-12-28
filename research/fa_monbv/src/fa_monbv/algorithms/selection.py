"""View selection using estimated gains."""

import numpy as np
from numpy.typing import NDArray


FloatArray = NDArray[np.float64]


def _validate_fraction_array(
    values: FloatArray,
) -> FloatArray:
    """Validate a vector of fractions between zero and one."""

    values = np.asarray(values, dtype=np.float64)

    if values.ndim != 1 or values.size == 0:
        raise ValueError("Expected a non-empty 1D array.")

    if not np.all(np.isfinite(values)):
        raise ValueError("Values must be finite.")

    if np.any((values < 0) | (values > 1)):
        raise ValueError("Values must be between 0 and 1.")

    return values


def expected_gain(
    gain_if_accepted: FloatArray,
    success_probability: FloatArray,
) -> FloatArray:
    """Estimate gain per attempt from conditional gain."""

    gains = _validate_fraction_array(gain_if_accepted)

    probabilities = _validate_fraction_array(
        success_probability
    )

    if gains.shape != probabilities.shape:
        raise ValueError("Input arrays must have equal shapes.")

    return gains * probabilities


def select_best_view(
    predicted_gains: FloatArray,
) -> int:
    """Select the first candidate with maximum predicted gain."""

    gains = _validate_fraction_array(predicted_gains)

    best_index = 0

    for i in range(1, gains.size):

        if gains[i] > gains[best_index]:
            best_index = i

    return best_index


# ============================================================
# NumPy-Based View Selection
# ============================================================

def select_best_view_numpy(
    predicted_gains: FloatArray,
) -> int:
    """
    Select the candidate with maximum predicted gain.

    Mathematical definition:
        v* = argmax G_hat(H, v)

    Returns the first maximum when candidates are tied.
    """

    gains = _validate_fraction_array(predicted_gains)

    # CORE OPTIMIZATION OPERATION

    return int(np.argmax(gains))