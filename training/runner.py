"""Bounded supervised CPU demo, immutable checkpoint lineage and review-only reports."""

import json
import logging
import random
import re
import time
from dataclasses import dataclass
from uuid import uuid4

from ai.contracts.core import ArtifactRef
from training.metrics import Predictor, Score, evaluate
from training.rdls import Analysis, DatasetRegistry, Partition, Target, identifier
from training.records import Archive, ResearchError, fingerprint, finite, load, require, save
from training.resources import peak_rss_bytes

ALGORITHM = "synthetic-affine-sgd-v1"
CHECKPOINT_VERSION = 2
logger = logging.getLogger("menuar.training")

type FitRows = tuple[tuple[float, float], ...]


def _attempt_event(event: str, pin: ArtifactRef, attempt_id: str, **observations) -> None:
    if re.fullmatch("[a-f0-9]{32}", pin.identifier):
        logger.info(
            json.dumps(
                {
                    "event": event,
                    "experiment_id": pin.identifier,
                    "attempt_id": attempt_id,
                    **observations,
                }
            )
        )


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
class AttemptStart:
    attempt_id: str
    experiment: ArtifactRef
    resumed_from: ArtifactRef | None
    interrupt_after: int | None

    def __post_init__(self):
        identifier(self.attempt_id)


@dataclass(frozen=True, slots=True)
class Checkpoint:
    attempt_id: str
    experiment: ArtifactRef
    dataset: ArtifactRef
    config_sha256: str
    algorithm: str
    epoch: int
    parameters: tuple[float, float]
    previous: ArtifactRef | None

    def __post_init__(self):
        identifier(self.attempt_id)
        require(type(self.epoch) is int and 1 <= self.epoch <= 300, "invalid_checkpoint_epoch")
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


def _initial_weights(config: Config) -> tuple[float, float]:
    return random.Random(config.seed).uniform(-0.02, 0.02), 0.0


def _train_epoch(
    fit: FitRows, config: Config, epoch: int, weights: tuple[float, float]
) -> tuple[float, float]:
    order = list(fit)
    random.Random(config.seed + epoch).shuffle(order)
    slope, bias = weights
    for x, y in order:
        error = slope * x + bias - y
        slope -= config.learning_rate * error * x
        bias -= config.learning_rate * error
    require(finite(slope) and finite(bias), "nonfinite_training_state")
    return slope, bias


def _over_budget(config: Config, started: float) -> bool:
    return (
        time.monotonic() - started >= config.max_seconds or peak_rss_bytes() > config.max_rss_bytes
    )


class Runner:
    def __init__(self, archive: Archive, baseline: Predictor, runtime: tuple[str, str, str, str]):
        self.archive = archive
        self.baseline = baseline
        self.runtime = runtime

    def register(self, experiment: Experiment) -> ArtifactRef:
        self._check(experiment)
        self._targets(experiment)
        return save(self.archive, "experiment", experiment, binding=f"run-{experiment.run_id}")

    def _experiment(self, pin: ArtifactRef) -> Experiment:
        experiment = load(self.archive, pin, "experiment", Experiment)
        self._check(experiment)
        require(self.archive.resolve(f"run-{experiment.run_id}") == pin, "unregistered_experiment")
        return experiment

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

    def _targets(self, experiment: Experiment) -> tuple[Target, ...]:
        targets = DatasetRegistry(self.archive).targets(experiment.dataset)
        analysis = load(self.archive, experiment.analysis, "analysis", Analysis)
        require(
            analysis.dataset == experiment.dataset and analysis.targets == targets,
            "analysis_lineage_mismatch",
        )
        return targets

    def _attempt_start(self, attempt_id: str, pin: ArtifactRef) -> AttemptStart:
        start_pin = self.archive.resolve(f"attempt-start-{attempt_id}")
        require(start_pin is not None, "unregistered_attempt_start")
        start = load(self.archive, start_pin, "attempt_start", AttemptStart)
        require(start.attempt_id == attempt_id and start.experiment == pin, "foreign_attempt_start")
        return start

    def _restore(
        self,
        resume: ArtifactRef,
        pin: ArtifactRef,
        experiment: Experiment,
        fit: FitRows,
        started: float,
    ) -> Checkpoint:
        config = experiment.config
        config_digest = fingerprint(experiment.config)
        upper = config.epochs + 1
        history = []
        ref = resume
        while ref is not None:
            require(not _over_budget(config, started), "verification_budget_exceeded")
            current = load(self.archive, ref, "checkpoint", Checkpoint, version=CHECKPOINT_VERSION)
            require(
                current.experiment == pin
                and current.dataset == experiment.dataset
                and current.config_sha256 == config_digest
                and current.algorithm == experiment.algorithm
                and 0 < current.epoch < upper,
                "incompatible_checkpoint",
            )
            require(
                self.archive.resolve(f"checkpoint-{current.attempt_id}-{current.epoch}") == ref,
                "unregistered_checkpoint",
            )
            history.append((ref, current))
            upper = current.epoch
            ref = current.previous

        # The verified list advances from seeded initialization through the exact
        # checkpoint schedule and all explicitly registered resume boundaries.
        epoch, previous, start = 0, None, None
        weights = _initial_weights(config)
        for ref, current in reversed(history):
            if start is None or start.attempt_id != current.attempt_id:
                start = self._attempt_start(current.attempt_id, pin)
                require(start.resumed_from == previous, "checkpoint_resume_lineage_mismatch")
                require(
                    start.interrupt_after is None or epoch < start.interrupt_after <= config.epochs,
                    "invalid_interruption_point",
                )
            scheduled = (epoch // config.checkpoint_every + 1) * config.checkpoint_every
            end = start.interrupt_after or config.epochs
            require(epoch < current.epoch == min(scheduled, end), "checkpoint_history_gap")
            while epoch < current.epoch:
                require(not _over_budget(config, started), "verification_budget_exceeded")
                weights = _train_epoch(fit, config, epoch, weights)
                epoch += 1
            require(weights == current.parameters, "checkpoint_replay_mismatch")
            previous = ref
        return history[0][1]

    @staticmethod
    def _fit_rows(targets: tuple[Target, ...], config: Config) -> FitRows:
        require(len(targets) <= config.max_examples, "example_budget_exceeded")
        fit = tuple(
            (row.observable_m, row.reference_m)
            for row in targets
            if row.partition is Partition.TRAIN
            and row.reference_m is not None
            and row.observable_m is not None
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
        return fit

    def run(
        self,
        pin: ArtifactRef,
        *,
        resume: ArtifactRef | None = None,
        interrupt_after: int | None = None,
    ) -> tuple[ArtifactRef, Attempt]:
        started, cpu_started = time.monotonic(), time.process_time()
        experiment = self._experiment(pin)
        config = experiment.config
        targets = self._targets(experiment)
        fit = self._fit_rows(targets, config)
        checkpoint = self._restore(resume, pin, experiment, fit, started) if resume else None
        weights = checkpoint.parameters if checkpoint else _initial_weights(config)
        epoch = checkpoint.epoch if checkpoint else 0
        require(
            interrupt_after is None
            or (type(interrupt_after) is int and epoch < interrupt_after <= config.epochs),
            "invalid_interruption_point",
        )
        attempt_id = uuid4().hex
        save(
            self.archive,
            "attempt_start",
            AttemptStart(attempt_id, pin, resume, interrupt_after),
            binding=f"attempt-start-{attempt_id}",
        )
        _attempt_event("attempt_started", pin, attempt_id, resumed=resume is not None)
        last = resume
        status, reason = "complete", None
        while epoch < config.epochs:
            if _over_budget(config, started):
                status, reason = "failed", "resource_budget_exceeded"
                break
            try:
                weights = _train_epoch(fit, config, epoch, weights)
            except ResearchError as error:
                status, reason = "failed", str(error)
                break
            epoch += 1
            if epoch % config.checkpoint_every == 0 or epoch in (config.epochs, interrupt_after):
                try:
                    last = save(
                        self.archive,
                        "checkpoint",
                        Checkpoint(
                            attempt_id,
                            pin,
                            experiment.dataset,
                            fingerprint(config),
                            experiment.algorithm,
                            epoch,
                            weights,
                            last,
                        ),
                        binding=f"checkpoint-{attempt_id}-{epoch}",
                        version=CHECKPOINT_VERSION,
                    )
                except ResearchError:
                    status, reason = "failed", "checkpoint_write_failed"
                    break
            if epoch == interrupt_after and epoch < config.epochs:
                status, reason = "interrupted", "fixture_interruption"
                break
        if status == "complete" and _over_budget(config, started):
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
            attempt_id,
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
        try:
            receipt = save(self.archive, "attempt", attempt, binding=f"attempt-{attempt_id}")
        except ResearchError:
            _attempt_event("attempt_receipt_failed", pin, attempt_id, category="storage")
            raise
        category = {
            "resource_budget_exceeded": "budget",
            "checkpoint_write_failed": "storage",
            "nonfinite_training_state": "invalid_state",
            "fixture_interruption": "interruption",
        }.get(reason, "evaluation" if reason else None)
        _attempt_event(
            "attempt_finished",
            pin,
            attempt_id,
            status=status,
            category=category,
            elapsed_seconds=attempt.elapsed_s,
            cpu_seconds=attempt.cpu_s,
            peak_rss_bytes=attempt.peak_rss_bytes,
            epochs=epoch,
        )
        return receipt, attempt

    def candidate(
        self, pin: ArtifactRef, attempt_pin: ArtifactRef
    ) -> tuple[ArtifactRef, Candidate]:
        candidate = self._candidate_report(pin, attempt_pin)
        return save(self.archive, "candidate", candidate), candidate

    def verify_candidate(self, reference: ArtifactRef) -> Candidate:
        """Recompute a stored report against its registered evidence without writing."""
        recorded = load(self.archive, reference, "candidate", Candidate)
        expected = self._candidate_report(recorded.experiment, recorded.attempt)
        require(recorded == expected, "candidate_report_mismatch")
        return recorded

    def _candidate_report(self, pin: ArtifactRef, attempt_pin: ArtifactRef) -> Candidate:
        started = time.monotonic()
        experiment = self._experiment(pin)
        attempt = load(self.archive, attempt_pin, "attempt", Attempt)
        require(attempt.experiment == pin, "foreign_attempt")
        identifier(attempt.attempt_id)
        require(
            self.archive.resolve(f"attempt-{attempt.attempt_id}") == attempt_pin,
            "unregistered_attempt",
        )
        start = self._attempt_start(attempt.attempt_id, pin)
        require(attempt.resumed_from == start.resumed_from, "attempt_resume_lineage_mismatch")
        ready = (
            attempt.status == "complete"
            and attempt.reason is None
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
            targets = self._targets(experiment)
            fit = self._fit_rows(targets, experiment.config)
            checkpoint = self._restore(attempt.checkpoint, pin, experiment, fit, started)
            ready = checkpoint.epoch == experiment.config.epochs == attempt.epochs_completed and (
                checkpoint.attempt_id == attempt.attempt_id
                or (start.resumed_from == attempt.checkpoint and start.interrupt_after is None)
            )
            slope, bias = checkpoint.parameters

            def predict(value: float) -> float:
                return slope * value + bias

            ready = ready and (
                attempt.train == evaluate(targets, Partition.TRAIN, predict)
                and attempt.validation == evaluate(targets, Partition.VALIDATION, predict)
                and attempt.baseline_validation
                == evaluate(targets, Partition.VALIDATION, self.baseline.predict)
            )
        return Candidate(
            pin,
            attempt_pin,
            attempt.checkpoint,
            "ready_for_review" if ready else "incomplete",
            "synthetic_only_no_promotion",
        )
