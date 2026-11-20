
from ai.smoke_test import training_step


def test_training_step():
    gradient, weight = training_step()

    assert gradient == 6.0
    assert abs(weight - 2.4) < 1e-6
