"""Bounded supervised CPU demo, immutable checkpoint lineage and review-only reports."""

import random
import time
from dataclasses import dataclass
from uuid import uuid4

from ai.contracts.core import ArtifactRef
from training.metrics import Predictor, Score, evaluate
from training.rdls import Analysis, DatasetRegistry, Partition, identifier
from training.records import Archive, ResearchError, fingerprint, finite, load, require, save
from training.resources import peak_rss_bytes

ALGORITHM = "synthetic-affine-sgd-v1"


@dataclass(frozen=True, slots=True)
class Config:
    seed: int
    epochs: int
    learning_rate: float
    max_examples: int
    max_seconds: float
    max_rss_bytes: int
    checkpoint_every: int

    def __post_init__(self):
        require(type(self.seed) is int and 0 <= self.seed < 2**32, "invalid_seed")
        require(type(self.epochs) is int and 1 <= self.epochs <= 300, "invalid_epoch_budget")
        require(
            finite(self.learning_rate) and 0 < self.learning_rate <= 0.25, "invalid_learning_rate"
        )
        require(
            type(self.max_examples) is int and 2 <= self.max_examples <= 128,
            "invalid_example_budget",
        )
        require(finite(self.max_seconds) and 0 < self.max_seconds <= 120, "invalid_time_budget")
        require(
            type(self.max_rss_bytes) is int and 1 <= self.max_rss_bytes <= 2**32,
            "invalid_memory_budget",
        )
        require(
            type(self.checkpoint_every) is int and 1 <= self.checkpoint_every <= self.epochs,
            "invalid_checkpoint_interval",
        )


@dataclass(frozen=True, slots=True)
class Experiment:
    scope: str
    run_id: str
    dataset: ArtifactRef
    analysis: ArtifactRef
    config: Config
    algorithm: str
    baseline: str
    code_revision: str
    source_digest: str
    lock_sha256: str
    environment: str
    limitations: tuple[str, ...] = (
        "Authored scalar fixtures only",
        "No real-food, physical scale or deployment evidence",
    )

    def __post_init__(self):
        identifier(self.scope)
        identifier(self.run_id)
        require(self.algorithm == ALGORITHM, "incompatible_algorithm")
        for digest in (self.source_digest, self.lock_sha256):
            require(
                len(digest) == 64 and all(char in "0123456789abcdef" for char in digest),
                "invalid_code_pin",
            )
        require(
            bool(self.baseline and self.code_revision and self.environment),
            "missing_experiment_pin",
        )
        require(
            type(self.limitations) is tuple
            and bool(self.limitations)
            and all(
                type(item) is str and 0 < len(item.strip()) <= 200 for item in self.limitations
            ),
            "missing_experiment_limitations",
        )


@dataclass(frozen=True, slots=True)
class Checkpoint:
    experiment: ArtifactRef
    dataset: ArtifactRef
    config_sha256: str
    algorithm: str
    epoch: int
    parameters: tuple[float, float]
    previous: ArtifactRef | None

    def __post_init__(self):
        require(type(self.epoch) is int and 0 <= self.epoch <= 300, "invalid_checkpoint_epoch")
        require(
            type(self.parameters) is tuple
            and len(self.parameters) == 2
            and all(finite(value) for value in self.parameters),
            "invalid_parameters",
        )


@dataclass(frozen=True, slots=True)
class Attempt:
    attempt_id: str
    experiment: ArtifactRef
    resumed_from: ArtifactRef | None
    status: str
    reason: str | None
    checkpoint: ArtifactRef | None
    epochs_completed: int
    train: tuple[Score, ...]
    validation: tuple[Score, ...]
    baseline_validation: tuple[Score, ...]
    elapsed_s: float
    cpu_s: float
    peak_rss_bytes: int


@dataclass(frozen=True, slots=True)
class Candidate:
    experiment: ArtifactRef
    attempt: ArtifactRef
    checkpoint: ArtifactRef | None
    evidence_status: str
    promotion: str


class Runner:
    def __init__(self, archive: Archive, baseline: Predictor, runtime: tuple[str, str, str, str]):
        self.archive = archive
        self.baseline = baseline
        self.runtime = runtime

    def register(self, experiment: Experiment) -> ArtifactRef:
        self._check(experiment)
        self._targets(experiment)
        return save(self.archive, "experiment", experiment, key=f"run-{experiment.run_id}")

    def _check(self, experiment: Experiment) -> None:
        require(experiment.scope == self.archive.scope, "foreign_experiment_scope")
        require(experiment.baseline == self.baseline.key, "incompatible_baseline")
        require(
            (
                experiment.code_revision,
                experiment.source_digest,
                experiment.lock_sha256,
                experiment.environment,
            )
            == self.runtime,
            "incompatible_runtime",
        )

    def _targets(self, experiment: Experiment):
        targets = DatasetRegistry(self.archive).targets(experiment.dataset)
        analysis = load(self.archive, experiment.analysis, "analysis", Analysis)
        require(
            analysis.dataset == experiment.dataset and analysis.targets == targets,
            "analysis_lineage_mismatch",
        )
        return targets

    def _restore(self, resume: ArtifactRef, pin: ArtifactRef, experiment: Experiment) -> Checkpoint:
        tip = current = load(self.archive, resume, "checkpoint", Checkpoint)
        config_digest = fingerprint(experiment.config)
        upper = experiment.config.epochs + 1
        while True:
            require(
                current.experiment == pin
                and current.dataset == experiment.dataset
                and current.config_sha256 == config_digest
                and current.algorithm == experiment.algorithm
                and 0 < current.epoch < upper,
                "incompatible_checkpoint",
            )
            if current.previous is None:
                return tip
            upper = current.epoch
            current = load(self.archive, current.previous, "checkpoint", Checkpoint)

    def run(
        self,
        pin: ArtifactRef,
        *,
        resume: ArtifactRef | None = None,
        interrupt_after: int | None = None,
    ) -> tuple[ArtifactRef, Attempt]:
        started, cpu_started = time.monotonic(), time.process_time()
        experiment = load(self.archive, pin, "experiment", Experiment)
        self._check(experiment)
        config = experiment.config
        checkpoint = self._restore(resume, pin, experiment) if resume is not None else None
        targets = self._targets(experiment)
        require(len(targets) <= config.max_examples, "example_budget_exceeded")
        fit = tuple(
            (row.observable_m, row.reference_m)
            for row in targets
            if row.partition is Partition.TRAIN and row.reference_m is not None
        )
        require(
            len(fit) >= 2
            and any(
                row.reference_m is not None
                for row in targets
                if row.partition is Partition.VALIDATION
            ),
            "paired_partitions_required",
        )
        randomizer = random.Random(config.seed)
        weights = checkpoint.parameters if checkpoint else (randomizer.uniform(-0.02, 0.02), 0.0)
        epoch = checkpoint.epoch if checkpoint else 0
        require(
            interrupt_after is None
            or (type(interrupt_after) is int and epoch < interrupt_after <= config.epochs),
            "invalid_interruption_point",
        )
        last = resume
        status, reason = "complete", None
        while epoch < config.epochs:
            if (
                time.monotonic() - started >= config.max_seconds
                or peak_rss_bytes() > config.max_rss_bytes
            ):
                status, reason = "failed", "resource_budget_exceeded"
                break
            order = list(fit)
            random.Random(config.seed + epoch).shuffle(order)
            slope, bias = weights
            for x, y in order:
                error = slope * x + bias - y
                slope -= config.learning_rate * error * x
                bias -= config.learning_rate * error
            if not finite(slope) or not finite(bias):
                status, reason = "failed", "nonfinite_training_state"
                break
            weights = (slope, bias)
            epoch += 1
            if epoch % config.checkpoint_every == 0 or epoch in (config.epochs, interrupt_after):
                try:
                    last = save(
                        self.archive,
                        "checkpoint",
                        Checkpoint(
                            pin,
                            experiment.dataset,
                            fingerprint(config),
                            experiment.algorithm,
                            epoch,
                            weights,
                            last,
                        ),
                    )
                except ResearchError:
                    status, reason = "failed", "checkpoint_write_failed"
                    break
            if epoch == interrupt_after and epoch < config.epochs:
                status, reason = "interrupted", "fixture_interruption"
                break
        if status == "complete" and (
            time.monotonic() - started >= config.max_seconds
            or peak_rss_bytes() > config.max_rss_bytes
        ):
            status, reason = "failed", "resource_budget_exceeded"

        def predict(x: float) -> float:
            return weights[0] * x + weights[1]

        train, validation, baseline = (), (), ()
        if status != "failed":
            try:
                train = evaluate(targets, Partition.TRAIN, predict)
                validation = evaluate(targets, Partition.VALIDATION, predict)
                baseline = evaluate(targets, Partition.VALIDATION, self.baseline.predict)
            except ResearchError as error:
                status, reason = "failed", str(error)
        attempt = Attempt(
            uuid4().hex,
            pin,
            resume,
            status,
            reason,
            last,
            epoch,
            train,
            validation,
            baseline,
            time.monotonic() - started,
            time.process_time() - cpu_started,
            peak_rss_bytes(),
        )
        return save(self.archive, "attempt", attempt), attempt

    def candidate(
        self, pin: ArtifactRef, attempt_pin: ArtifactRef
    ) -> tuple[ArtifactRef, Candidate]:
        experiment = load(self.archive, pin, "experiment", Experiment)
        self._check(experiment)
        attempt = load(self.archive, attempt_pin, "attempt", Attempt)
        require(attempt.experiment == pin, "foreign_attempt")
        ready = (
            attempt.status == "complete"
            and attempt.checkpoint is not None
            and all(
                len(group) == 2
                and all(
                    score.value is not None and score.evaluated and not score.missing
                    for score in group
                )
                for group in (attempt.train, attempt.validation, attempt.baseline_validation)
            )
        )
        if ready:
            checkpoint = self._restore(attempt.checkpoint, pin, experiment)
            ready = checkpoint.epoch == experiment.config.epochs == attempt.epochs_completed
            targets = self._targets(experiment)
            slope, bias = checkpoint.parameters

            def predict(value: float) -> float:
                return slope * value + bias

            ready = ready and (
                attempt.train == evaluate(targets, Partition.TRAIN, predict)
                and attempt.validation == evaluate(targets, Partition.VALIDATION, predict)
                and attempt.baseline_validation
                == evaluate(targets, Partition.VALIDATION, self.baseline.predict)
            )
        candidate = Candidate(
            pin,
            attempt_pin,
            attempt.checkpoint,
            "ready_for_review" if ready else "incomplete",
            "synthetic_only_no_promotion",
        )
        return save(self.archive, "candidate", candidate), candidate
