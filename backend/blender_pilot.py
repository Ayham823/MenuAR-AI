"""Bounded Stage 14 Blender pilot. Use a fresh private root with an approved local Blender."""

import argparse
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from secrets import token_urlsafe
from uuid import uuid4

from ai.contracts.core import ContractError
from backend.access import Principal, provision
from backend.app import prepare
from backend.backup import create_backup, restore_backup
from backend.blender_authority import Approval, AttemptLedger, verify_private
from backend.blender_runtime import (
    aggregate_bytes,
    capacity,
    discover,
    host_memory,
    qualify,
    run_view,
)
from backend.database import transaction
from backend.dataset_cli import _service, _verify_runtime, runtime_pins
from backend.dataset_pipeline import ingest, inspect_dataset
from backend.errors import Fault
from backend.services import Service
from backend.settings import Settings
from training.blender_adapter import AuthoredBlender, make_batch
from training.blender_evidence import (
    LAYERS,
    PRIVATE_SCHEMA,
    VIEW_FILES,
    AttemptProof,
    ExecutionProof,
    FamilyProof,
    family_bytes,
    job_bytes,
    verify_view,
    view_digest,
)
from training.blender_geometry import (
    DISK_RESERVE,
    HELD_VIEWS,
    MAX_VIEWS,
    OUTPUT_LIMIT,
    SCENES,
    SCRATCH_LIMIT,
    Mesh,
    build_job,
    mesh_for,
    projection_anchors,
    scene_for,
    verify_mesh,
)
from training.dataset_fixture import INDEX, batch_bytes
from training.dataset_media import MAX_MEDIA_BYTES
from training.records import ResearchError, canonical, require


def _write(path: Path, data: bytes):
    with path.open("xb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def _read_view(directory: Path) -> dict[str, bytes]:
    require(
        directory.is_dir() and not directory.is_symlink() and not directory.is_junction(),
        "blender_output_path",
    )
    require(
        {path.name for path in directory.iterdir()} == set(VIEW_FILES),
        "blender_worker_unexpected_output",
    )
    result = {}
    for name in VIEW_FILES:
        path = directory / name
        info = path.lstat()
        require(
            stat.S_ISREG(info.st_mode)
            and not path.is_junction()
            and 0 < info.st_size <= MAX_MEDIA_BYTES,
            "blender_worker_output_limit",
        )
        with path.open("rb") as handle:
            raw = handle.read(MAX_MEDIA_BYTES + 1)
        require(len(raw) == info.st_size, "blender_worker_output_changed")
        result[name] = raw
    return result


def _mesh_obj(meshes) -> bytes:
    text = ["# MenuAR project-authored mesh, canonical session metres"]
    offset = 1
    for mesh in meshes:
        text.append(f"o instance_{mesh.instance}")
        text.extend("v " + " ".join(f"{x:.9f}" for x in vertex) for vertex in mesh.vertices)
        text.extend("f " + " ".join(str(x + offset) for x in face) for face in mesh.quads)
        offset += len(mesh.vertices)
    return ("\n".join(text) + "\n").encode("ascii")


def _camera_svg(job) -> bytes:
    # Top-view camera geometry. Built without image or renderer dependencies.
    rows = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 630">',
        '<rect width="640" height="630" fill="#101820"/>',
        '<text x="32" y="45" fill="white" font-size="28">Planned camera positions</text>',
        '<text x="32" y="78" fill="#bac9d5" font-size="17">Session X/Z overhead view</text>',
        '<circle cx="320" cy="315" r="190" fill="none" stroke="#36455a"/>',
        '<rect x="292" y="291" width="56" height="48" fill="#e1e7ef"/>',
    ]
    for camera in job.cameras:
        x, _, z = camera.pose.translation
        u, v = 320 + x * 231, 315 - z * 231
        color = "#f6b85e" if camera.held else "#57c3cb"
        rows.extend(
            (
                f'<line x1="{u:.2f}" y1="{v:.2f}" x2="320" y2="315" stroke="{color}" opacity=".55"/>',
                f'<circle cx="{u:.2f}" cy="{v:.2f}" r="7" fill="{color}"/>',
                f'<text x="{u + 8:.2f}" y="{v - 9:.2f}" fill="white" font-size="15">{camera.camera_id}</text>',
            )
        )
    rows.extend(
        (
            '<text x="32" y="568" fill="#57c3cb" font-size="17">Disclosed</text>',
            '<text x="150" y="568" fill="#f6b85e" font-size="17">Held</text>',
            "</svg>",
        )
    )
    return "\n".join(rows).encode("ascii")


def plan(root: Path, seed: int) -> dict:
    root.mkdir(mode=0o777 if os.name == "nt" else 0o700)
    references = {}
    for scene in SCENES:
        mesh = mesh_for(scene)
        metrics = verify_mesh(scene, mesh)
        job = build_job(scene.family, seed, {"status": "planning_only"})
        _write(root / f"{scene.family}-planned-cameras.svg", _camera_svg(job))
        _write(root / f"{scene.family}-authored.obj", _mesh_obj(mesh))
        references[scene.family] = metrics
    result = {"status": "analytic_plan_only", "rendered_views": 0, "references": references}
    _write(root / "plan.json", canonical(result))
    return result


def _payloads_for_families(proof, dataset_dir: Path, rendered: dict) -> dict[str, bytes]:
    ancillary, inputs = {}, {}
    for view in proof.disclosed:
        for name, pin in zip(VIEW_FILES, view.files, strict=True):
            data = rendered[view.camera_id][name]
            if name in LAYERS:
                inputs[pin.sha256] = data
            else:
                ancillary[pin.sha256] = data
    dataset_dir.mkdir()
    for digest, raw in inputs.items():
        _write(dataset_dir / f"{digest}.pnm", raw)
    return ancillary


def _admit(family_root: Path, proof: FamilyProof, disclosed: dict, pins, authorize) -> dict:
    scope, token = uuid4().hex, token_urlsafe(32)
    settings = Settings(family_root / "store")
    service = Service(settings, prepare(settings))
    with transaction(settings.database, write=True) as connection:
        provision(
            connection, Principal(uuid4().hex, scope, "research", "development", "operator"), token
        )
    directory = family_root / "batch"
    auxiliary = _payloads_for_families(proof, directory, disclosed)
    batch = make_batch(proof, scope, f"blender-{proof.family}", 1, None)
    _write(directory / INDEX, batch_bytes(batch))
    adapter = AuthoredBlender(proof, auxiliary, authorize=authorize)

    def verify():
        _verify_runtime(pins)
        authorize()

    report = ingest(service, token, scope, directory, pins, blender=adapter, verify_runtime=verify)
    require(
        ingest(service, token, scope, directory, pins, blender=adapter, verify_runtime=verify)
        == report,
        "blender_dataset_replay_mismatch",
    )
    manifest, digest = create_backup(settings, family_root / "backup")
    restored = Settings(family_root / "restored")
    restore_backup(family_root / "backup", restored.root, digest)
    require(
        inspect_dataset(_service(restored), token, scope, batch.dataset_id, 1) == report,
        "blender_dataset_restore_mismatch",
    )
    return {"dataset": report, "backup_sha256": digest, "restored_artifacts": len(manifest.blobs)}


def _family(
    executable,
    renderer,
    name,
    seed,
    scratch_root,
    retained_root,
    pins,
    *,
    approval=None,
    ledger=None,
    owner=None,
    run_roots=(),
) -> dict:
    require(
        approval is not None and ledger is not None and owner is not None,
        "blender_official_approval_required",
    )
    scene = scene_for(name)
    mesh = mesh_for(scene)
    job = build_job(name, seed, asdict(renderer))
    metrics = verify_mesh(scene, mesh)
    family = retained_root / name
    family.mkdir(mode=0o777 if os.name == "nt" else 0o700)
    (family / "disclosed").mkdir(mode=0o777 if os.name == "nt" else 0o700)
    held = family / "held-private"
    held.mkdir(mode=0o777 if os.name == "nt" else 0o700)
    verify_private(held)
    specification = job_bytes(job)
    job_digest = sha256(specification).hexdigest()
    _write(family / "job.json", specification)
    _write(family / "authored.obj", _mesh_obj(mesh))
    _write(family / "planned-cameras.svg", _camera_svg(job))
    disclosed, held_proofs, receipts, observations, attempts = {}, [], [], {}, []
    for index, camera in enumerate(job.cameras):
        capacity(scratch_root)
        work = scratch_root / camera.camera_id
        work.mkdir(mode=0o777 if os.name == "nt" else 0o700)
        spec = work / "spec.json"
        _verify_runtime(pins)
        approval.verify_identity()
        number, nonce = ledger.reserve(owner, camera.camera_id, camera.held, job_digest)
        _write(
            spec,
            canonical(
                {
                    "scene": asdict(scene),
                    "attempt": nonce,
                    "mesh": [asdict(m) for m in mesh],
                    "camera": asdict(camera),
                    "anchors": projection_anchors(scene),
                    "sampling_seed": (seed + index) % 2147483647,
                }
            ),
        )
        _write(
            work / "started.json",
            canonical(
                {
                    "camera": camera.camera_id,
                    "held": camera.held,
                    "attempt": number,
                    "nonce": nonce,
                    "job_sha256": job_digest,
                }
            ),
        )
        try:
            usage = run_view(
                executable, spec, work, retained_root, scratch_root, run_roots=run_roots
            )
            ledger.transition(nonce, rendered=True)
            data = _read_view(work / "output")
            view, _ = verify_view(scene, camera, renderer, data, attempt=nonce)
            require(
                aggregate_bytes(run_roots, "retained") + sum(map(len, data.values()))
                <= OUTPUT_LIMIT
                and shutil.disk_usage(family).free - sum(map(len, data.values())) >= DISK_RESERVE,
                "blender_persistent_output_budget",
            )
            target = (held if camera.held else family / "disclosed") / camera.camera_id
            target.mkdir(mode=0o777 if os.name == "nt" else 0o700)
            if camera.held:
                verify_private(target)
            for path, raw in data.items():
                _write(target / path, raw)
            if camera.held:
                held_proofs.append(view)
            else:
                disclosed[camera.camera_id] = data
                receipts.append(view)
            attempt = AttemptProof(
                number,
                nonce,
                camera.camera_id,
                camera.held,
                view_digest(view),
                usage.wall_s,
                usage.sampled_cpu_s,
                usage.monitored_memory_bytes,
                usage.peak_scratch_bytes,
                usage.remaining_bytes,
            )
            observations[camera.camera_id] = asdict(usage)
            _write(
                work / "verified.json",
                canonical({"view": asdict(view), "attempt": asdict(attempt)}),
            )
            ledger.transition(nonce, proof=attempt)
            attempts.append(attempt)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            ledger.transition(nonce, failure=str(error)[:500])
            _write(
                work / "failure.json",
                canonical(
                    {
                        "camera": camera.camera_id,
                        "reason": type(error).__name__,
                        "detail": str(error),
                    }
                ),
            )
            raise
    require(len(held_proofs) == HELD_VIEWS, "blender_held_count")
    evaluated = json.loads(disclosed[receipts[0].camera_id]["observed.json"])
    extracted = tuple(
        Mesh(
            row["instance"],
            tuple(tuple(v) for v in row["vertices"]),
            tuple(tuple(q) for q in row["quads"]),
        )
        for row in evaluated["meshes"]
    )
    _write(family / "evaluated.obj", _mesh_obj(extracted))
    sealed_held = canonical(
        {"schema": PRIVATE_SCHEMA, "version": 1, "payload": [asdict(v) for v in held_proofs]}
    )
    _write(held / "manifest.json", sealed_held)
    proof = FamilyProof(
        name,
        seed,
        renderer,
        job_digest,
        sha256(sealed_held).hexdigest(),
        tuple(receipts),
        ExecutionProof(pins, tuple(attempts)),
    )

    # Registry and analytic checks for the first family must pass before the next family starts.
    def authorize():
        approval.verify_identity()
        ledger.verify(proof.execution.attempts, job_digest, owner)
        verify_private(held)
        require(
            (held / "manifest.json").read_bytes() == sealed_held, "blender_held_manifest_changed"
        )
        for view in held_proofs:
            location = held / view.camera_id
            verify_private(location)
            stored = _read_view(location)
            require(
                tuple(sha256(stored[n]).hexdigest() for n in VIEW_FILES)
                == tuple(pin.sha256 for pin in view.files),
                "blender_held_bytes_changed",
            )

    authorize()
    reserve = 32 * 1024**2 + 8 * sum(sum(map(len, files.values())) for files in disclosed.values())
    require(
        aggregate_bytes(run_roots, "retained") + reserve <= OUTPUT_LIMIT
        and shutil.disk_usage(family).free - reserve >= DISK_RESERVE,
        "blender_admission_disk_budget",
    )
    admission = _admit(family, proof, disclosed, pins, authorize)
    authorize()
    _write(family / "manifest.json", family_bytes(proof))
    _write(family / "resources.json", canonical(observations))
    require(aggregate_bytes(run_roots, "retained") <= OUTPUT_LIMIT, "blender_retained_limit")
    require(aggregate_bytes(run_roots, "scratch") <= SCRATCH_LIMIT, "blender_scratch_limit")
    require(shutil.disk_usage(family).free >= DISK_RESERVE, "blender_minimum_free_disk")
    return {
        "family": name,
        "status": "verified_family_pending_independent_review",
        "attempts": [asdict(row) for row in attempts],
        "rendered_views": len(job.cameras),
        "disclosed_views": len(receipts),
        "held_views": len(held_proofs),
        "mesh": metrics,
        "lineage": admission,
        "sample": f"{name}/disclosed/{receipts[0].camera_id}/preview.png",
        "view_validation": [asdict(v) for v in receipts],
        "worker_usage": observations,
    }


def pilot(
    root: Path, explicit: Path | None, seed: int, all_families: bool, *, receipt: Path | None = None
) -> dict:
    executable = discover(explicit)
    require(receipt is not None, "blender_official_approval_required")
    root = root.resolve()
    host = capacity(root.parent, reserve_scratch=True)
    pins = runtime_pins()
    approval = Approval(receipt, executable)
    renderer = approval.profile
    ledger = AttemptLedger(approval.ledger)
    registry = SCENES if all_families else SCENES[:1]
    with ledger.lease() as owner:
        prior = ledger.run_roots()
        require(
            ledger.counts()["attempted"] + len(registry) * 8 <= MAX_VIEWS,
            "blender_cumulative_attempt_budget",
        )
        require(
            not any(root.is_relative_to(path) or path.is_relative_to(root) for path in prior),
            "blender_nested_run_root",
        )
        require(
            aggregate_bytes(prior, "scratch") < SCRATCH_LIMIT
            and aggregate_bytes(prior, "retained") < OUTPUT_LIMIT,
            "blender_aggregate_storage_budget",
        )
        # On Windows inherit the verified parent's DACL. Python's special 0700
        # directory creation can install a different DACL on a fresh directory.
        if os.name == "nt":
            verify_private(root.parent)
        root.mkdir(mode=0o777 if os.name == "nt" else 0o700)
        verify_private(root)
        ledger.register_root(owner, root)
        run_roots = (*prior, root)
        scratch, retained = root / "scratch", root / "retained"
        scratch.mkdir(mode=0o777 if os.name == "nt" else 0o700)
        retained.mkdir(mode=0o777 if os.name == "nt" else 0o700)
        _write(
            root / "started.json",
            canonical(
                {
                    "runtime": asdict(pins),
                    "renderer": asdict(renderer),
                    "host": host,
                    "previous_roots": len(prior),
                }
            ),
        )
        families = []
        try:
            for scene in registry:
                _verify_runtime(pins)
                families.append(
                    _family(
                        executable,
                        renderer,
                        scene.family,
                        seed,
                        scratch,
                        retained,
                        pins,
                        approval=approval,
                        ledger=ledger,
                        owner=owner,
                        run_roots=run_roots,
                    )
                )
            _verify_runtime(pins)
            approval.verify_identity()
            result = {
                "status": "rendered_and_verified",
                "host": host,
                "renderer": asdict(renderer),
                "runtime": asdict(pins),
                "families": families,
                "cumulative_counts": ledger.counts(),
                "rendered_views": sum(family["rendered_views"] for family in families),
                "scratch_bytes": aggregate_bytes(run_roots, "scratch"),
                "retained_bytes": aggregate_bytes(run_roots, "retained"),
                "free_disk_bytes": shutil.disk_usage(root).free,
                "enforcement": "single-worker with 100 ms resource polling, no OS memory or disk quota",
            }
            _write(root / "pilot.json", canonical(result))
            return result
        except (Fault, OSError, ValueError, subprocess.SubprocessError) as error:
            _write(
                root / "failure.json",
                canonical(
                    {
                        "status": "partial" if families else "failed",
                        "error": type(error).__name__,
                        "detail": str(error),
                        "verified_families": [row["family"] for row in families],
                        "cumulative_counts": ledger.counts(),
                    }
                ),
            )
            raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    audit = commands.add_parser("audit")
    audit.add_argument("--blender", type=Path)
    render = commands.add_parser("pilot")
    render.add_argument("root", type=Path)
    render.add_argument("--blender", type=Path)
    render.add_argument("--approval", type=Path, required=True)
    render.add_argument("--all-families", action="store_true")
    schedule = commands.add_parser("plan")
    schedule.add_argument("root", type=Path)
    for command in (render, schedule):
        command.add_argument("--seed", type=int, default=17)
    args = parser.parse_args()
    try:
        if args.command == "audit":
            total, available = host_memory()
            host = {
                "os": platform.system(),
                "logical_cpus": os.cpu_count(),
                "ram_bytes": total,
                "available_ram_bytes": available,
                "free_disk_bytes": shutil.disk_usage(Path.cwd()).free,
            }
            try:
                executable = discover(args.blender)
                capacity(Path.cwd(), reserve_scratch=True)
                result = {
                    "status": "qualified_binary",
                    "host": host,
                    "profile": asdict(qualify(executable)),
                }
            except ResearchError as error:
                print(
                    json.dumps(
                        {
                            "status": "blocked",
                            "host": host,
                            "reason": str(error),
                            "rendered_views": 0,
                        }
                    )
                )
                raise SystemExit(1) from None
        elif args.command == "plan":
            result = plan(args.root, args.seed)
        else:
            result = pilot(
                args.root, args.blender, args.seed, args.all_families, receipt=args.approval
            )
    except (Fault, ContractError, ValueError, OSError, subprocess.SubprocessError) as error:
        print(error.code if isinstance(error, Fault) else str(error), file=sys.stderr)
        raise SystemExit(1) from None
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
