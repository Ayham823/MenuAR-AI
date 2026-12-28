"""Surface coverage and reference gain calculations."""

import numpy as np
from numpy.typing import NDArray


BoolMask = NDArray[np.bool_]
FloatArray = NDArray[np.float64]


# ============================================================
# 1. Input Validation
# ============================================================

def _validate_mask(mask: BoolMask) -> None:
    """Validate a non-empty one-dimensional boolean mask."""

    if not isinstance(mask, np.ndarray):
        raise TypeError("Mask must be a NumPy array.")

    if mask.dtype != np.bool_:
        raise TypeError("Mask must contain boolean values.")

    if mask.ndim != 1:
        raise ValueError("Mask must be one-dimensional.")

    if mask.size == 0:
        raise ValueError("Mask cannot be empty.")


def _validate_mask_pair(
    observed: BoolMask,
    visible: BoolMask,
) -> None:
    """Validate two compatible surface masks."""

    _validate_mask(observed)
    _validate_mask(visible)

    if observed.shape != visible.shape:
        raise ValueError("Masks must have equal shapes.")


# ============================================================
# 2. Surface Coverage
# ============================================================

def coverage(
    observed: BoolMask,
    weights: FloatArray | None = None,
) -> float:
    """
    Compute the fraction of observed surface area.

    Equal-area coverage:
        C = observed_count / total_count

    Weighted coverage:
        C = observed_area / total_area

    Returns a value between 0 and 1.
    """

    _validate_mask(observed)

    # Equal-area surface elements
    if weights is None:

        observed_count = np.count_nonzero(observed)

        total_count = observed.size

        return float(observed_count / total_count)

    # Weighted surface elements
    weights = np.asarray(weights, dtype=np.float64)

    if weights.shape != observed.shape:
        raise ValueError(
            "Weights and mask must have equal shapes."
        )

    if not np.all(np.isfinite(weights)):
        raise ValueError("Weights must be finite.")

    if np.any(weights <= 0):
        raise ValueError("Weights must be positive.")

    total_area = np.sum(weights)

    if not np.isfinite(total_area):
        raise ValueError("Total area must be finite.")

    observed_area = np.sum(weights[observed])

    # CORE MATHEMATICAL EQUATION
    # C(S) = A(U) / A(Omega)

    return float(observed_area / total_area)


# ============================================================
# 3. New Information — Core Mathematical Operation
# ============================================================

def new_information(
    observed: BoolMask,
    visible: BoolMask,
) -> BoolMask:
    """
    Identify surface elements visible from the candidate
    viewpoint that have not been observed previously.

    Mathematical definition:
        New = Visible \\ Observed

    Boolean equivalent:
        New = Visible AND NOT Observed
    """

    _validate_mask_pair(observed, visible)

    # CORE RESEARCH OPERATION
    # R(v) \ U_t

    return visible & ~observed


# ============================================================
# 4. Reference Marginal Coverage Gain
# ============================================================

def reference_gain(
    observed: BoolMask,
    visible: BoolMask,
    weights: FloatArray | None = None,
) -> float:
    """
    Compute the reference marginal coverage gain.

    Mathematical definition:
        G(S, v) = C(S union {v}) - C(S)

    Equivalent definition:
        G(S, v) = Area(New) / Area(Omega)

    Reference visibility must only be used for
    scientific evaluation and supervised target generation.
    """

    # Identify previously unseen surface elements
    new_elements = new_information(observed, visible)

    # CORE MATHEMATICAL EQUATION
    # G(S, v) = A(R(v) \ U_t) / A(Omega)

    return coverage(new_elements, weights)


# ============================================================
# 5. Observation State Update
# ============================================================

def update_observed(
    observed: BoolMask,
    visible: BoolMask,
) -> BoolMask:
    """
    Update the observed surface after an accepted capture.

    Mathematical definition:
        U(t+1) = U(t) union R(v)

    Returns a new mask without modifying the input masks.
    """

    _validate_mask_pair(observed, visible)

    # CORE RESEARCH OPERATION
    # U(t+1) = U(t) union R(v)

    return observed | visible