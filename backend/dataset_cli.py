"""Create and verify a local Stage 14 authored-fixture dataset."""

import argparse
import json
import os
import platform
import stat
import subprocess
import sys
import tracemalloc
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from secrets import token_urlsafe
from time import perf_counter, process_time
from uuid import uuid4

from ai.contracts.core import ArtifactRef, ContractError
from backend.access import Principal, provision
from backend.app import prepare
from backend.backup import BackupError, create_backup, restore_backup
from backend.database import transaction
from backend.dataset_pipeline import ingest, inspect_dataset
from backend.errors import Fault
from backend.services import Service
from backend.settings import Settings
from backend.storage import ArtifactStore
from training.dataset_fixture import generate
from training.dataset_ingest import SOURCES, RuntimePins
from training.records import ResearchError, require

_RUNTIME_PATHS = (
    "backend",
    "training",
    "ai",
    "pyproject.toml",
    "uv.lock",
    "frontend/package-lock.json",
    ".github/workflows/foundation.yml",
)


def runtime_pins(repo: Path | None = None) -> RuntimePins:
    repo = repo if repo is not None else Path(__file__).resolve().parents[1]

    def git(*args: str) -> bytes:
        return subprocess.check_output(["git", *args], cwd=repo)

    revision = git("rev-parse", "--verify", "HEAD").decode("ascii").strip()
    require(
        not git("status", "--porcelain=v1", "--untracked-files=all", "--", *_RUNTIME_PATHS),
        "fixture_runtime_checkout_has_changes",
    )
    index = git("ls-files", "-v", "-z", "--", *_RUNTIME_PATHS)
    require(
        all(entry.startswith(b"H ") for entry in index.split(b"\x00") if entry),
        "fixture_runtime_unverified_index",
    )

    def lock_digest(path: str) -> str:
        committed = git("show", f"{revision}:{path}")
        file = repo / path
        require(
            stat.S_ISREG(file.lstat().st_mode) and not file.is_junction(),
            "fixture_runtime_lock_changed",
        )
        with file.open("rb") as handle:
            # Allow checkout CRLF conversion while bounding the local read.
            working = handle.read(2 * len(committed) + 1)
        require(
            working.replace(b"\r\n", b"\n") == committed.replace(b"\r\n", b"\n"),
            "fixture_runtime_lock_changed",
        )
        return sha256(committed).hexdigest()

    pins = RuntimePins(revision, lock_digest("uv.lock"), lock_digest("frontend/package-lock.json"))
    require(
        git("rev-parse", "--verify", "HEAD").decode("ascii").strip() == revision,
        "fixture_runtime_identity_changed",
    )
    return pins


def _verify_runtime(expected: RuntimePins) -> None:
    require(runtime_pins() == expected, "fixture_runtime_identity_changed")


def _service(settings: Settings) -> Service:
    service = Service(settings, ArtifactStore(settings.root, settings.max_artifact_bytes))
    service.require_ready()
    return service


def demo(root: Path, runtime: RuntimePins) -> dict:
    def verify():
        _verify_runtime(runtime)

    verify()
    wall, cpu = perf_counter(), process_time()
    tracemalloc.start()
    try:
        root.mkdir()
        scope, token = uuid4().hex, token_urlsafe(32)
        settings = Settings(root / "store")
        service = Service(settings, prepare(settings))
        with transaction(settings.database, write=True) as connection:
            provision(
                connection,
                Principal(uuid4().hex, scope, "research", "development", "operator"),
                token,
            )
        directory = root / "input"
        generate(directory, scope, "planes", seed=17)
        start = perf_counter()
        first = ingest(service, token, scope, directory, runtime, verify_runtime=verify)
        ingest_seconds = perf_counter() - start
        require(
            first == ingest(service, token, scope, directory, runtime, verify_runtime=verify),
            "fixture_replay_mismatch",
        )
        archive = root / "backup"
        manifest, digest = create_backup(settings, archive)
        restored = Settings(root / "restored")
        restore_backup(archive, restored.root, digest)
        require(
            inspect_dataset(_service(restored), token, scope, "planes", 1) == first,
            "fixture_restore_mismatch",
        )
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    verify()
    return {
        **first,
        "scope": scope,
        "restore_verified": True,
        "restored_artifacts": len(manifest.blobs),
        "backup_manifest_sha256": digest,
        "measurement": {
            "os": platform.system(),
            "python": platform.python_version(),
            "cpu_count": os.cpu_count(),
            "process_cpu_s": round(process_time() - cpu, 6),
            "elapsed_s": round(perf_counter() - wall, 6),
            "ingest_s": round(ingest_seconds, 6),
            "peak_traced_python_bytes": peak,
            "committed_media_and_record_bytes": sum(blob.size_bytes for blob in manifest.blobs),
            "source_envelope_and_media_bytes": sum(
                path.stat().st_size for path in directory.iterdir()
            ),
            "database_snapshot_bytes": manifest.database.size_bytes,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("sources")
    generate_cmd = commands.add_parser("generate")
    generate_cmd.add_argument("directory", type=Path)
    generate_cmd.add_argument("dataset_id")
    generate_cmd.add_argument("--scope", required=True)
    generate_cmd.add_argument("--seed", type=int, default=17)
    generate_cmd.add_argument("--validation-percent", type=int, default=25)
    generate_cmd.add_argument("--revision", type=int, default=1)
    generate_cmd.add_argument("--parent", nargs=2, metavar=("ARTIFACT_ID", "SHA256"))
    demo_cmd = commands.add_parser("demo")
    demo_cmd.add_argument("root", type=Path)
    ingest_cmd = commands.add_parser("ingest")
    ingest_cmd.add_argument("directory", type=Path)
    report_cmd = commands.add_parser("report")
    report_cmd.add_argument("dataset_id")
    report_cmd.add_argument("revision", type=int)
    report_cmd.add_argument("--samples", action="store_true")
    for command in (ingest_cmd, report_cmd):
        command.add_argument("--root", type=Path, required=True)
        command.add_argument("--scope", required=True)
    args = parser.parse_args()
    try:
        if args.command == "sources":
            result = [asdict(source) for source in SOURCES]
        elif args.command == "generate":
            batch = generate(
                args.directory,
                args.scope,
                args.dataset_id,
                seed=args.seed,
                validation_percent=args.validation_percent,
                revision=args.revision,
                parent=ArtifactRef(*args.parent) if args.parent else None,
            )
            result = {
                "dataset_id": batch.dataset_id,
                "revision": batch.revision,
                "samples": len(batch.samples),
            }
        elif args.command == "demo":
            result = demo(args.root, runtime_pins())
        else:
            runtime = runtime_pins()
            service = _service(Settings(args.root))
            token = os.environ.get("MENUAR_ACCESS_TOKEN", "")
            if args.command == "ingest":
                result = ingest(
                    service,
                    token,
                    args.scope,
                    args.directory,
                    runtime,
                    verify_runtime=lambda: _verify_runtime(runtime),
                )
            else:
                result = inspect_dataset(
                    service,
                    token,
                    args.scope,
                    args.dataset_id,
                    args.revision,
                    detailed=args.samples,
                )
            _verify_runtime(runtime)
    except (Fault, ResearchError, ContractError, BackupError, ValueError) as error:
        print(error.code if isinstance(error, Fault) else error, file=sys.stderr)
        raise SystemExit(1) from None
    except (OSError, subprocess.SubprocessError):
        print("dataset_local_io_or_checkout_failed", file=sys.stderr)
        raise SystemExit(1) from None
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
