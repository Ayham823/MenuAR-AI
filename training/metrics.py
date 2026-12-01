"""Versioned scalar error definitions and matched synthetic evaluation."""

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from training.rdls import Partition, Target
from training.records import finite, require


@dataclass(frozen=True, slots=True)
class Metric:
    identifier: str
    version: int
    unit: str
    definition: str
    input_requirement: str
    limitation: str


METRICS = (
    Metric(
        "mae",
        1,
        "m",
        "Mean absolute residual",
        "Paired aligned scalar lengths",
        "No geometric, volume or real-food claim",
    ),
    Metric(
        "rmse",
        1,
        "m",
        "Square root of mean squared residual",
        "Paired aligned scalar lengths",
        "Sensitive to large errors; no physical validation",
    ),
)


@dataclass(frozen=True, slots=True)
class Score:
    metric: str
    version: int
    unit: str
    value: float | None
    evaluated: int
    missing: int


class Predictor(Protocol):
    key: str

    def predict(self, observable_m: float) -> float: ...


class IdentityBaseline:
    key = "identity-v1"

    def predict(self, observable_m: float) -> float:
        return observable_m


class ZeroBaseline:
    key = "zero-v1"

    def predict(self, observable_m: float) -> float:
        return 0.0


def evaluate(
    targets: tuple[Target, ...],
    partition: Partition,
    predict: Callable[[float], float],
) -> tuple[Score, ...]:
    require(partition in (Partition.TRAIN, Partition.VALIDATION), "partition_forbidden")
    residuals = []
    missing = 0
    for target in targets:
        if target.partition is not partition:
            continue
        if target.reference_m is None or target.observable_m is None:
            missing += 1
            continue
        value = predict(target.observable_m)
        require(finite(value), "invalid_prediction")
        residuals.append(value - target.reference_m)
    count = len(residuals)
    estimates = (
        math.fsum(abs(x) for x in residuals) / count if count else None,
        math.sqrt(math.fsum(x * x for x in residuals) / count) if count else None,
    )
    return tuple(
        Score(metric.identifier, metric.version, metric.unit, value, count, missing)
        for metric, value in zip(METRICS, estimates, strict=True)
    )
