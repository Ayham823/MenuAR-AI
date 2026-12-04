"""Generate fixed synthetic handoff inputs and verify local acceptance receipts."""

import argparse
import base64
import json
import os
import re
import subprocess
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from pydantic import ValidationError

from backend.app import prepare
from backend.errors import Fault
from backend.exchange import (
    IMPORT,
    MAX_PACKET_BYTES,
    Packet,
    Selection,
    SelectionManifest,
    SourcePin,
    _bytes,
    _operator,
    _record,
    _verified_local,
    _write_new,
)
from backend.services import Service
from backend.settings import Settings
from backend.storage import ArtifactStore
from backend.wire import canonical

OPERATION = "cr017.synthetic_fixture"
REPOSITORY = Path(__file__).resolve().parents[1]


def _git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=REPOSITORY)


def _environment() -> dict:
    return {
        "code_revision": _git("rev-parse", "HEAD").decode("ascii").strip(),
        "cpu_lock_sha256": sha256(_git("show", "HEAD:uv.lock")).hexdigest(),
        "browser_lock_sha256": sha256(_git("show", "HEAD:frontend/package-lock.json")).hexdigest(),
    }


def _scene(label: str) -> bytes:
    document = canonical(
        {
            "asset": {"version": "2.0", "generator": f"MenuAR AI synthetic fixture {label}"},
            "scene": 0,
            "scenes": [{}],
        }
    ).encode("ascii")
    document += b" " * (-len(document) % 4)
    return (
        b"glTF\x02\x00\x00\x00"
        + (20 + len(document)).to_bytes(4, "little")
        + len(document).to_bytes(4, "little")
        + b"JSON"
        + document
    )


def generate(
    service: Service,
    token: str,
    scope: str,
    recipient: str,
    label: str,
    spec_path: Path,
    *,
    export_id: str,
) -> SelectionManifest:
    if (
        not all(re.fullmatch(r"[a-f0-9]{32}", value) for value in (scope, recipient, export_id))
        or scope == recipient
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}", label)
    ):
        raise Fault(422, "invalid_fixture_selection")
    if os.path.lexists(spec_path):
        raise Fault(409, "exchange_output_exists")
    environment = _environment()
    evidence = canonical(
        {"fixture": label, "source": "authored synthetic CR-017", "version": 1}
    ).encode("ascii")
    pin = SourcePin(
        role="research_evidence",
        identifier=f"cr017-{label}",
        sha256=sha256(evidence).hexdigest(),
    )

    def select(payload: bytes, kind: str, media: str, role):
        upload = {
            "kind": kind,
            "media_type": media,
            "sha256": sha256(payload).hexdigest(),
            "content_b64": base64.b64encode(payload).decode("ascii"),
        }

        def publish(records):
            _operator(records)
            return records.upload(upload)

        row = service.write(
            token, scope, OPERATION, upload["sha256"], upload, publish, private=True
        )
        return Selection(artifact_id=row["id"], role=role, lineage=(pin,))

    spec = SelectionManifest(
        **environment,
        export_id=export_id,
        recipient_scope=recipient,
        purpose="synthetic_development",
        rights="reviewed_synthetic_exchange",
        items=(
            select(evidence, "evidence", "application/json", "research_evidence"),
            select(_scene(label), "reconstruction", "model/gltf-binary", "geometry"),
        ),
    )
    _write_new(spec_path, spec.model_dump_json().encode("utf-8"))
    return spec


def verify(service: Service, token: str, scope: str, packet_path: Path, digest: str) -> dict:
    """Read a committed receipt and recheck approved bytes, lineage and local storage."""
    raw = _bytes(packet_path, MAX_PACKET_BYTES)
    if sha256(raw).hexdigest() != digest:
        raise Fault(422, "fixture_approval_digest_mismatch")
    try:
        packet = Packet.model_validate_json(raw)
    except ValidationError as error:
        raise Fault(422, "fixture_invalid_packet") from error
    if packet.recipient_scope != scope or any(
        getattr(packet, field) != value for field, value in _environment().items()
    ):
        raise Fault(422, "fixture_scope_or_checkout_mismatch")

    def check(records):
        _operator(records)
        saved = _record(records, IMPORT, packet.export_id)
        if saved is None or saved["identity_id"] != records.identity:
            raise Fault(404, "fixture_receipt_missing")
        receipt = json.loads(saved["response_json"])
        manifest = packet.model_dump(mode="json", exclude={"items"})
        if (
            receipt["packet_sha256"] != digest
            or any(receipt[key] != val for key, val in manifest.items())
            or len(receipt["items"]) != len(packet.items)
        ):
            raise Fault(409, "fixture_receipt_mismatch")
        for item, row in zip(packet.items, receipt["items"], strict=True):
            expected = item.model_dump(mode="json", exclude={"artifact"})
            if row["sha256"] != item.artifact.sha256 or any(
                row[key] != val for key, val in expected.items()
            ):
                raise Fault(409, "fixture_receipt_mismatch")
            _verified_local(records, item, row["local_id"])
        return receipt

    return service.read(token, scope, check, private=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    fixture = commands.add_parser("generate")
    fixture.add_argument("--recipient", required=True)
    fixture.add_argument("--label", required=True)
    fixture.add_argument("--export-id")
    fixture.add_argument("spec", type=Path)
    proof = commands.add_parser("verify")
    proof.add_argument("--sha256", required=True)
    proof.add_argument("packet", type=Path)
    args = parser.parse_args()
    if not os.environ.get("MENUAR_DATA_DIR"):
        parser.error("MENUAR_DATA_DIR must identify the independent local fixture store")
    token = os.environ.get("MENUAR_ACCESS_TOKEN", "")
    settings = Settings.from_environment()
    try:
        if args.command == "generate":
            service = Service(settings, prepare(settings))
            spec = generate(
                service,
                token,
                args.scope,
                args.recipient,
                args.label,
                args.spec,
                export_id=args.export_id or uuid4().hex,
            )
            output = {"export_id": spec.export_id, "item_count": len(spec.items)}
        else:
            service = Service(settings, ArtifactStore(settings.root, settings.max_artifact_bytes))
            service.require_ready()
            output = verify(service, token, args.scope, args.packet, args.sha256)
    except Fault as error:
        parser.exit(1, f"{error.code}\n")
    print(canonical(output))


if __name__ == "__main__":
    main()
