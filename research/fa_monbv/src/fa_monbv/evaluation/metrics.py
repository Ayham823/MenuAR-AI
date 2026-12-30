"""Scientific evaluation metrics for viewpoint selection."""

import numpy as np
from numpy.typing import NDArray


FloatArray = NDArray[np.float64]


def _validate_gains(values: FloatArray) -> FloatArray:
    """Validate measured or estimated coverage fractions."""

    values = np.asarray(values, dtype=np.float64)

    if values.ndim != 1 or values.size == 0:
        raise ValueError("Expected a non-empty 1D array.")

    if not np.all(np.isfinite(values)):
        raise ValueError("Gains must be finite.")

    if np.any((values < 0) | (values > 1)):
        raise ValueError("Gains must be between 0 and 1.")

    return values


def regret(
    reference_gains: FloatArray,
    selected_index: int,
) -> float:
    """Calculate one-step regret against the best reference view."""

    gains = _validate_gains(reference_gains)

    if not 0 <= selected_index < gains.size:
        raise IndexError("Invalid selected view index.")

    best_gain = np.max(gains)

    selected_gain = gains[selected_index]

    return float(best_gain - selected_gain)


def mean_squared_error(
    predicted_gains: FloatArray,
    reference_gains: FloatArray,
) -> float:
    """Calculate mean squared prediction error."""

    predicted = _validate_gains(predicted_gains)
    reference = _validate_gains(reference_gains)

    if predicted.shape != reference.shape:
        raise ValueError("Input arrays must have equal shapes.")

    errors = predicted - reference

    squared_errors = errors ** 2

    return float(np.mean(squared_errors))