"""NBV-00 D0: deterministic synthetic calculation example."""

import numpy as np

from fa_monbv.mathematics.coverage import (
    coverage,
    reference_gain,
    update_observed,
)

from fa_monbv.algorithms.selection import select_best_view

from fa_monbv.evaluation.metrics import (
    regret,
    mean_squared_error,
)


def main() -> None:

    surface_size = 1000

    observed = np.zeros(surface_size, dtype=bool)

    observed[:400] = True

    view_a = np.zeros(surface_size, dtype=bool)
    view_a[:260] = True
    view_a[400:440] = True

    view_b = np.zeros(surface_size, dtype=bool)
    view_b[:230] = True
    view_b[400:520] = True

    view_c = np.zeros(surface_size, dtype=bool)
    view_c[:120] = True
    view_c[400:560] = True

    views = [view_a, view_b, view_c]

    names = ["A", "B", "C"]

    # Synthetic predictions for educational validation
    predicted_gains = np.array([0.06, 0.15, 0.13])

    selected_index = select_best_view(predicted_gains)

    # Reference information is used only for evaluation
    reference_gains = np.array([
        reference_gain(observed, view)
        for view in views
    ])

    oracle_index = int(np.argmax(reference_gains))

    updated = update_observed(
        observed,
        views[selected_index],
    )

    initial_coverage = coverage(observed)

    final_coverage = coverage(updated)

    decision_regret = regret(
        reference_gains,
        selected_index,
    )

    prediction_mse = mean_squared_error(
        predicted_gains,
        reference_gains,
    )

    print("FA-MONBV Research Lab")
    print("NBV-00 | D0 | Synthetic Example")
    print("-" * 45)

    print(f"Initial coverage: {initial_coverage:.2%}")

    for i, name in enumerate(names):

        print(
            f"View {name}: "
            f"predicted={predicted_gains[i]:.2%}, "
            f"reference={reference_gains[i]:.2%}"
        )

    print("-" * 45)

    print(f"Selected view: {names[selected_index]}")
    print(f"Oracle view: {names[oracle_index]}")
    print(f"Final coverage: {final_coverage:.2%}")
    print(f"Regret: {decision_regret * 100:.2f} pp")
    print(f"MSE: {prediction_mse:.8f}")


if __name__ == "__main__":
    main()