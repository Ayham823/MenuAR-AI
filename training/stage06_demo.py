"""Run the complete bounded fixture in a fresh local Stage 05 data root."""

import argparse
import json
import platform
import secrets
import subprocess
import time
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from backend.access import Principal, provision
from backend.database import transaction
from backend.services import Service
from backend.settings import Settings
from backend.stage06_archive import ScopedArchive
from training.metrics import IdentityBaseline
from training.rdls import (
    Analysis,
    Bundle,
    DatasetRegistry,
    Entry,
    Length,
    Manifest,
    ManualFixture,
    Origin,
    Partition,
    Reference,
    ReferenceKind,
    Rights,
    Source,
    Support,
    Unit,
    ingest_manual_fixture,
)
from training.records import Archive, ResearchError, canonical, require, save
from training.resources import peak_rss_bytes
from training.runner import ALGORITHM, Config, Experiment, Runner


def fixture_entry(
    archive: Archive,
    index: int,
    partition: Partition,
    *,
    manual: bool = False,
    kind: ReferenceKind = ReferenceKind.SYNTHETIC,
    paired: bool = True,
    rights: Rights = Rights.APPROVED,
    alignment: str = "identity",
) -> Entry:
    sample = f"sample-{index}"
    group = f"dish-{index}"
    pair = f"pair-{index}"
    x = index / 10
    length = Length(x, Unit.M, "fixture-axis", Support.INFERRED, 0.01)
    if manual:
        fixture = ManualFixture(
            archive.scope,
            sample,
            group,
            "synthetic_fixture",
            pair if paired else None,
            "Simulated manual export",
            "unknown",
            rights,
            length,
        )
        result = ingest_manual_fixture(
            archive,
            canonical({"schema": "manual_fixture", "version": 1, "payload": asdict(fixture)}),
        )
    else:
        result = save(
            archive,
            "fixture_source",
            Source(
                archive.scope,
                sample,
                group,
                Origin.SYNTHETIC,
                rights,
                "Authored fixture observable",
                "fixture-v1",
            ),
        )
    reference = save(
        archive,
        "fixture_source",
        Source(
            archive.scope,
            sample,
            group,
            Origin.SYNTHETIC,
            Rights.APPROVED,
            f"Fixture reference {kind.value}",
            "fixture-v1",
        ),
    )
    bundle = Bundle(
        sample,
        result,
        pair if paired else None,
        length,
        Reference(
            reference,
            pair,
            kind,
            Length(
                (1.5 * x + 0.2) * 100,
                Unit.CM,
                "fixture-axis",
                Support.OBSERVED if kind is ReferenceKind.SYNTHETIC else Support.INFERRED,
            ),
        ),
        alignment,
    )
    return Entry(sample, group, partition, save(archive, "bundle", bundle))


def provenance() -> tuple[str, str, str, str]:
    root = Path(__file__).resolve().parents[1]
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            stdin=subprocess.DEVNULL,
            text=True,
            timeout=10,
        ).strip()
    except (OSError, subprocess.SubprocessError) as error:
        raise ResearchError("runtime_provenance_unavailable") from error
    paths = sorted((root / "training").glob("*.py")) + [root / "backend/stage06_archive.py"]
    digest = sha256()
    for path in paths:
        digest.update(path.relative_to(root).as_posix().encode("ascii"))
        digest.update(b"\x00")
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    lock = sha256((root / "uv.lock").read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    environment = f"{platform.system()} {platform.machine()} Python {platform.python_version()}"
    return commit, digest.hexdigest(), lock, environment


def run_fixture_experiment(
    archive: Archive, data, analysis, runtime: tuple[str, str, str, str], name: str
) -> dict:
    """Run the authored CPU interruption, resume and candidate comparison."""
    scope = archive.scope
    runner = Runner(archive, IdentityBaseline(), runtime)
    run_pin = runner.register(
        Experiment(
            scope,
            name,
            data,
            analysis,
            Config(17, 240, 0.15, 12, 45, 256 * 1024**2, 40),
            ALGORITHM,
            "identity-v1",
            *runtime,
        )
    )
    first_pin, first = runner.run(run_pin, interrupt_after=80)
    require(
        first.status == "interrupted" and first.checkpoint is not None,
        "fixture_interruption_failed",
    )
    attempt_pin, attempt = runner.run(run_pin, resume=first.checkpoint)
    require(attempt.status == "complete", "fixture_training_failed")
    candidate_pin, candidate = runner.candidate(run_pin, attempt_pin)
    return {
        "experiment": asdict(run_pin),
        "interrupted_attempt": asdict(first_pin),
        "attempt_reference": asdict(attempt_pin),
        "attempt": asdict(attempt),
        "candidate_reference": asdict(candidate_pin),
        "candidate": asdict(candidate),
    }


def demo(root: Path, *, research_grant: tuple[Principal, str] | None = None) -> dict:
    from backend.app import prepare

    started = time.monotonic()
    require(
        not root.exists() and not root.is_symlink() and root.parent.is_dir(),
        "fresh_fixture_root_required",
    )
    settings = Settings(root)
    store = prepare(settings)
    principal, token = research_grant or (
        Principal(uuid4().hex, uuid4().hex, "research", "development", "operator"),
        secrets.token_urlsafe(32),
    )
    require(
        (principal.audience, principal.purpose, principal.role)
        == ("research", "development", "operator"),
        "fixture_research_grant_required",
    )
    scope = principal.scope
    with transaction(settings.database, write=True) as connection:
        provision(connection, principal, token)
    archive = ScopedArchive(Service(settings, store), token, scope)
    registry = DatasetRegistry(archive)

    review = registry.register(
        Manifest(
            scope,
            "manual-review",
            1,
            (
                fixture_entry(archive, 21, Partition.TRAIN, manual=True, paired=False),
                fixture_entry(
                    archive, 22, Partition.VALIDATION, manual=True, kind=ReferenceKind.TEACHER
                ),
                fixture_entry(archive, 23, Partition.TRAIN, manual=True, rights=Rights.UNKNOWN),
            ),
        )
    )
    quarantined = registry.targets(review)
    review_pin = save(archive, "analysis", Analysis(review, quarantined))

    entries = tuple(
        fixture_entry(archive, i, Partition.TRAIN if i <= 8 else Partition.VALIDATION)
        for i in range(1, 13)
    )
    data = registry.register(Manifest(scope, "affine-fixture", 1, entries))
    analysis = save(archive, "analysis", Analysis(data, registry.targets(data)))
    runtime = provenance()
    experiment = run_fixture_experiment(archive, data, analysis, runtime, "cpu-synthetic-v1")
    return {
        "dataset": asdict(data),
        "analysis": asdict(analysis),
        "manual_analysis": asdict(review_pin),
        "manual_outcomes": [item.reason for item in quarantined],
        **experiment,
        "fixture_elapsed_s": time.monotonic() - started,
        "fixture_peak_rss_bytes": peak_rss_bytes(),
        "environment": runtime[-1],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "root", type=Path, help="fresh fixture-only path under an existing directory"
    )
    args = parser.parse_args()
    print(json.dumps(demo(args.root.absolute()), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
