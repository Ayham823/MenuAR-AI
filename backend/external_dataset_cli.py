"""Operate the scoped Stage 14 external subset pipeline and its offline rehearsal."""

import argparse
import json
import os
import platform
import subprocess
import sys
import tracemalloc
from dataclasses import asdict
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from secrets import token_urlsafe
from struct import pack
from time import perf_counter, process_time
from uuid import uuid4
from zipfile import ZIP_STORED, BadZipFile, ZipFile, ZipInfo
from zlib import compress, crc32

from ai.contracts.core import ArtifactRef, ContractError
from ai.contracts.evidence import DatasetPartition, DatasetPin
from backend.access import Principal, provision
from backend.app import prepare
from backend.backup import BackupError, create_backup, restore_backup
from backend.database import transaction
from backend.dataset_cli import _service, _verify_runtime, runtime_pins
from backend.errors import Fault
from backend.external_authority import CurrentCustody
from backend.external_codec_evidence import DecoderEvidence
from backend.external_quarantine import BootstrapEvidence, bootstrap
from backend.external_registry import (
    SourceApproval,
    _qualify,
    acquire,
    inspect,
    qualify,
    source_manifest,
    use_dataset_pin,
)
from backend.services import Service
from backend.settings import Settings
from training.external_dataset import (
    ADAPTERS,
    MANIFEST,
    NATIVE_ITEM_BYTES,
    Asset,
    Delivery,
    File,
    Group,
    Subset,
)
from training.external_media import CAMERA_RECORD, FOODKIT_RECORD
from training.records import ResearchError, canonical, require


def envelope(schema: str, payload) -> bytes:
    return canonical({"schema": schema, "version": 1, "payload": payload})


def _file(name: str, raw: bytes) -> File:
    return File(name, len(raw), sha256(raw).hexdigest())


def _png(w, h, pixels):
    def chunk(t, raw):
        return pack(">I", len(raw)) + t + raw + pack(">I", crc32(t + raw))

    stride = w * 3
    data = b"".join(b"\x00" + pixels[i : i + stride] for i in range(0, len(pixels), stride))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + chunk(
            b"IDAT",
            compress(data),
        )
        + chunk(b"IEND", b"")
    )


def _planes(index):
    w, h = 16, 12
    pixels = bytes(
        (x * 13 + y * 3 if index == 0 else 230 - x * 13 + y) % 256
        for y in range(h)
        for x in range(w)
    )
    return w, h, pixels


def _nutrition_assets(group: str, index: int) -> dict[str, bytes]:
    w, h, plane = _planes(index)
    return {
        "rgb": f"P6\n{w} {h}\n255\n".encode() + bytes(x for n in plane for x in (n, n, n)),
        "depth": f"P5\n{w} {h}\n65535\n".encode() + pack(">H", 2100) * (w * h),
        "metadata": f"{group},300,200,7,22,2,1,ingr_0000000001,authored item,200,300,7,22,2\n".encode(),
    }


def _foodkit_assets(group: str, index: int) -> dict[str, bytes]:
    w, h, plane = _planes(index)
    return {
        "rgb": _png(w, h, bytes(x for n in plane for x in (n, n, n))),
        "mask": f"P5\n{w} {h}\n255\n".encode() + bytes(i % 2 for i in range(w * h)),
        "camera": envelope(
            CAMERA_RECORD,
            {
                "convention": "arkit-camera-to-world",
                "width": w,
                "height": h,
                "fx_px": 30,
                "fy_px": 30,
                "cx_px": 8,
                "cy_px": 6,
                "rotation": [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
                "translation": [0, 0, 1],
                "translation_unit": "m",
            },
        ),
        "metadata": envelope(
            FOODKIT_RECORD,
            {
                "object_id": group,
                "label": "authored fixture",
                "reported_mass_g": 240,
                "reported_volume_ml": 230,
                "reported_volume_uncertainty_ml": None,
                "reference_method": "authored demonstration value",
                "geometry_unit": "cm",
                "depth_unit_m": None,
                "mask_labels": [0, 1],
            },
        ),
        "video": f"YUV4MPEG2 W{w} H{h} F10:1 Ip C444\nFRAME\n".encode()
        + plane
        + bytes([128]) * w * h * 2,
        "mesh": b"v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n",
        "points": b"0 0 0\n0.5 0.5 0.5\n",
    }


def authored_subset(root: Path, scope: str, source: str) -> bytes:
    """Generate only newly authored examples with no network locators or rights claims."""
    root.mkdir()
    groups, deliveries = [], []
    for index in range(2):
        if source == "nutrition5k":
            group = f"dish_{index:010d}"
            raw = _nutrition_assets(group, index)
            assets = []
            for role, data in sorted(raw.items()):
                name = f"{group}-{role}.asset"
                deliveries.append(Delivery(_file(name, data), None, None, ()))
                (root / name).write_bytes(data)
                assets.append(Asset(role, name, None))
        else:
            group = f"foodkit-authored-{index}"
            name = f"{group}.zip"
            raw = _foodkit_assets(group, index)
            payload = BytesIO()
            with ZipFile(payload, "w", compression=ZIP_STORED) as arc:
                for role, data in sorted(raw.items()):
                    member = ZipInfo(f"{group}/{role}.asset")
                    member.create_system = 3  # Consistent ZIP metadata across operating systems.
                    member.external_attr = 0o100600 << 16
                    arc.writestr(member, data)
            assets = [Asset(role, name, f"{group}/{role}.asset") for role in sorted(raw)]
            blob = payload.getvalue()
            (root / name).write_bytes(blob)
            deliveries.append(
                Delivery(
                    _file(name, blob),
                    None,
                    None,
                    tuple(_file(asset.member, raw[asset.role]) for asset in assets),
                )
            )
        groups.append(Group(group, (f"{source}:{group}",), tuple(assets)))
    subset = Subset(
        scope,
        source,
        1,
        None,
        source,
        "fixture-v1",
        ADAPTERS[source],
        scope,
        tuple(deliveries),
        tuple(groups),
    )
    manifest = envelope(MANIFEST, asdict(subset))
    (root / "source-manifest.json").write_bytes(manifest)
    return manifest


def rehearsal(root: Path, runtime, verify) -> dict:
    verify()
    wall, cpu = perf_counter(), process_time()
    tracemalloc.start()
    try:
        root.mkdir()
        scope, token = uuid4().hex, token_urlsafe(32)
        settings = Settings(root / "store")
        service = Service(settings, prepare(settings))
        with transaction(settings.database, write=True) as db:
            provision(
                db, Principal(uuid4().hex, scope, "research", "development", "operator"), token
            )
        results = {}
        for source in ADAPTERS:
            staging = root / source
            manifest = authored_subset(staging, scope, source)
            start = perf_counter()
            first = _qualify(
                service, token, scope, manifest, staging, runtime, verify, approval=None
            )
            duration = perf_counter() - start
            require(
                _qualify(service, token, scope, manifest, staging, runtime, verify, approval=None)
                == first,
                "external_fixture_replay_mismatch",
            )
            results[source] = {
                "report": first,
                "qualification_s": round(duration, 6),
                "staging_bytes": sum(file.stat().st_size for file in staging.iterdir()),
            }
        backup = root / "backup"
        manifest, backup_digest = create_backup(settings, backup)
        restored = Settings(root / "restored")
        restore_backup(backup, restored.root, backup_digest)
        for source, observed in results.items():
            require(
                inspect(_service(restored), token, scope, source, 1, fixture=True)
                == observed["report"],
                "external_fixture_restore_mismatch",
            )
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    verify()
    return {
        "evidence_class": "authored_format_fixtures",
        "external_payloads_acquired": 0,
        "restored_artifacts": len(manifest.blobs),
        "restored_artifact_bytes": sum(blob.size_bytes for blob in manifest.blobs),
        "backup_sha256": backup_digest,
        "environment": {
            "os": platform.system(),
            "python": platform.python_version(),
            "runtime": asdict(runtime),
        },
        "elapsed_s": round(perf_counter() - wall, 6),
        "cpu_s": round(process_time() - cpu, 6),
        "peak_traced_python_bytes": peak,
        "datasets": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo")
    demo.add_argument("root", type=Path)
    for name in ("acquire", "qualify", "report", "authorize-use", "bootstrap"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--store", type=Path, required=True)
        cmd.add_argument("--scope", required=True)
        if name != "bootstrap":
            cmd.add_argument("--custody", type=Path, required=True)
        if name == "report":
            cmd.add_argument("dataset")
            cmd.add_argument("revision", type=int)
        elif name == "authorize-use":
            cmd.add_argument("artifact_id")
            cmd.add_argument("manifest_sha256")
        elif name == "bootstrap":
            cmd.add_argument("plan", type=Path)
            cmd.add_argument("quarantine", type=Path)
        else:
            cmd.add_argument("manifest", type=Path)
            cmd.add_argument("staging", type=Path)
            cmd.add_argument("--approval", type=Path, required=True)
            if name == "qualify":
                cmd.add_argument(
                    "--decoder-evidence", nargs=2, type=Path, metavar=("POLICY", "EXECUTION_LEDGER")
                )
                cmd.add_argument(
                    "--bootstrap-evidence",
                    nargs=3,
                    type=Path,
                    metavar=("PLAN", "ACQUISITION", "REVIEW"),
                )
    args = parser.parse_args()
    try:
        runtime = runtime_pins()

        def verify():
            _verify_runtime(runtime)

        if args.command == "demo":
            result = rehearsal(args.root, runtime, verify)
        else:
            service = _service(Settings(args.store, max_artifact_bytes=NATIVE_ITEM_BYTES))
            custody = (
                None
                if args.command == "bootstrap"
                else CurrentCustody(
                    source_manifest(args.custody),
                    os.environ.get("MENUAR_EXTERNAL_CUSTODY_SHA256", ""),
                )
            )
            token = os.environ.get("MENUAR_ACCESS_TOKEN", "")
            if args.command == "bootstrap":
                receipt = bootstrap(
                    service,
                    token,
                    args.scope,
                    source_manifest(args.plan),
                    os.environ.get("MENUAR_EXTERNAL_BOOTSTRAP_PLAN_SHA256", ""),
                    args.quarantine,
                    runtime,
                    verify,
                )
                result = {
                    "status": "checksum_verified_quarantine_only",
                    "objects": len(receipt.objects),
                    "plan_sha256": receipt.plan_sha256,
                }
            elif args.command == "authorize-use":
                pin = DatasetPin(
                    ArtifactRef(args.artifact_id, args.manifest_sha256),
                    DatasetPartition.DEVELOPMENT,
                )
                result = use_dataset_pin(
                    service,
                    token,
                    args.scope,
                    pin,
                    custody=custody,
                    action=lambda _: {"status": "authorized_development_use"},
                )
            elif args.command == "report":
                result = inspect(
                    service, token, args.scope, args.dataset, args.revision, custody=custody
                )
            else:
                manifest = source_manifest(args.manifest)
                decoder = getattr(args, "decoder_evidence", None)
                checksum_bootstrap = getattr(args, "bootstrap_evidence", None)
                approval = SourceApproval(
                    source_manifest(args.approval),
                    os.environ.get("MENUAR_EXTERNAL_APPROVAL_SHA256", ""),
                    custody=custody,
                    decoder_digest=os.environ.get("MENUAR_EXTERNAL_DECODER_SHA256"),
                    decoder_evidence=DecoderEvidence(
                        *(source_manifest(path) for path in decoder),
                        os.environ.get("MENUAR_EXTERNAL_DECODER_EXECUTION_SHA256", ""),
                    )
                    if decoder
                    else None,
                    bootstrap_evidence=BootstrapEvidence(
                        *(source_manifest(path) for path in checksum_bootstrap),
                        os.environ.get("MENUAR_EXTERNAL_BOOTSTRAP_REVIEW_SHA256", ""),
                    )
                    if checksum_bootstrap
                    else None,
                )
                if args.command == "acquire":
                    acquire(service, token, args.scope, manifest, approval, args.staging, verify)
                    result = {
                        "status": "checksum_verified_staging",
                        "manifest_sha256": sha256(manifest).hexdigest(),
                    }
                else:
                    result = qualify(
                        service,
                        token,
                        args.scope,
                        manifest,
                        args.staging,
                        runtime,
                        verify,
                        approval=approval,
                    )
            verify()
    except Fault as error:
        print(error.code, file=sys.stderr)
        raise SystemExit(1) from None
    except (
        ResearchError,
        ContractError,
        BackupError,
        BadZipFile,
        ValueError,
        OSError,
        subprocess.SubprocessError,
    ) as error:
        # Do not echo file paths, URL signatures, dataset field values or credentials.
        reason = str(error)
        print(
            reason
            if reason.isascii() and reason.replace("_", "").isalnum() and len(reason) <= 80
            else "external_operation_rejected",
            file=sys.stderr,
        )
        raise SystemExit(1) from None
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
