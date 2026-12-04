"""Bounded operator-mediated exchange of approved synthetic research artifacts."""

import argparse
import base64
import json
import os
import re
import stat
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import Field, ValidationError

from backend.app import prepare
from backend.errors import Fault
from backend.schemas import ArtifactUpload, Command, Digest, IDField
from backend.services import Service
from backend.settings import Settings
from backend.storage import sync_directory
from backend.wire import canonical

MAX_ITEMS = 8
MAX_ITEM_BYTES = 1024**2
MAX_PACKET_BYTES = 12 * 1024**2
MAX_SPEC_BYTES = 32 * 1024
IMPORT = "cr017.exchange.v1"
IMPORTED_ITEM = "cr017.exchange.item.v1"

Role = Literal[
    "manifest",
    "dataset_reference",
    "model_reference",
    "checkpoint_reference",
    "experiment_receipt",
    "geometry",
    "research_evidence",
    "approved_result",
]


class SourcePin(Command):
    role: Role
    identifier: Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:@-]{0,119}$")]
    sha256: Digest


class Selection(Command):
    artifact_id: IDField
    role: Role
    lineage: Annotated[tuple[SourcePin, ...], Field(min_length=1, max_length=8)]


class Context(Command):
    export_id: IDField
    recipient_scope: IDField
    code_revision: Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]
    cpu_lock_sha256: Digest
    browser_lock_sha256: Digest
    purpose: Literal["synthetic_development"]
    rights: Literal["reviewed_synthetic_exchange"]


class SelectionManifest(Context):
    items: Annotated[tuple[Selection, ...], Field(min_length=1, max_length=MAX_ITEMS)]


class ExchangeItem(Selection):
    size_bytes: Annotated[int, Field(ge=1, le=MAX_ITEM_BYTES)]
    artifact: ArtifactUpload


class Packet(Context):
    schema_version: Literal[1] = 1
    source_scope: IDField
    source_identity: IDField
    items: Annotated[tuple[ExchangeItem, ...], Field(min_length=1, max_length=MAX_ITEMS)]


def _operator(records) -> None:
    principal = records.principal
    principal.permit(write=True, private=True)
    if (principal.audience, principal.purpose, principal.role) != (
        "research",
        "development",
        "operator",
    ):
        raise Fault(403, "exchange_operator_required")


def _bytes(path: Path, limit: int) -> bytes:
    try:
        if path.is_junction() or not stat.S_ISREG(path.lstat().st_mode):
            raise Fault(422, "exchange_input_not_regular")
        with path.open("rb") as handle:
            data = handle.read(limit + 1)
    except OSError as error:
        raise Fault(422, "exchange_input_unavailable") from error
    if not 0 < len(data) <= limit:
        raise Fault(422, "exchange_input_limit")
    return data


def _write_new(path: Path, payload: bytes) -> None:
    if path.name.casefold().endswith(".pending"):
        raise Fault(422, "exchange_reserved_output_name")
    if path.parent.is_symlink() or path.parent.is_junction() or not path.parent.is_dir():
        raise Fault(422, "exchange_output_parent_invalid")
    if os.path.lexists(path):
        raise Fault(409, "exchange_output_exists")
    stage = path.parent / f".exchange-{uuid4().hex}.pending"
    try:
        with stage.open("xb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        # Same-directory hard linking publishes the completed file atomically and
        # fails if another writer has already claimed the destination.
        os.link(stage, path)
        sync_directory(path.parent)
        stage.unlink()
    except FileExistsError as error:
        raise Fault(409, "exchange_output_exists") from error
    except OSError as error:
        raise Fault(503, "exchange_output_unavailable") from error


def _policy(item: ExchangeItem) -> None:
    if item.role == "geometry":
        acceptable = {("reconstruction", "model/gltf-binary")}
    elif item.role in ("research_evidence", "experiment_receipt"):
        acceptable = {("evidence", "application/json"), ("manifest", "application/json")}
    else:
        acceptable = {("manifest", "application/json")}
    if (item.artifact.kind, item.artifact.media_type) not in acceptable:
        raise Fault(422, "exchange_role_media_mismatch")


def _json_object(payload: bytes) -> dict:
    document = json.loads(payload.decode("utf-8"))
    if not isinstance(document, dict):
        raise ValueError("expected object")
    canonical(document)
    return document


def _glb_envelope(payload: bytes) -> None:
    if (
        len(payload) < 20
        or payload[:8] != b"glTF\x02\x00\x00\x00"
        or int.from_bytes(payload[8:12], "little") != len(payload)
    ):
        raise ValueError("invalid GLB header")
    json_size = int.from_bytes(payload[12:16], "little")
    json_end = 20 + json_size
    if not json_size or json_size % 4 or json_end > len(payload) or payload[16:20] != b"JSON":
        raise ValueError("invalid GLB JSON chunk")
    asset = _json_object(payload[20:json_end]).get("asset")
    if not isinstance(asset, dict) or asset.get("version") != "2.0":
        raise ValueError("invalid GLB asset version")
    if json_end != len(payload):
        remainder = payload[json_end:]
        binary_size = int.from_bytes(remainder[:4], "little")
        if binary_size % 4 or len(remainder) != 8 + binary_size or remainder[4:8] != b"BIN\x00":
            raise ValueError("invalid GLB BIN chunk")


def _verify_items(packet: Packet) -> None:
    ids = {item.artifact_id for item in packet.items}
    if len(ids) != len(packet.items):
        raise Fault(422, "exchange_duplicate_item")
    for item in packet.items:
        _policy(item)
        try:
            payload = base64.b64decode(item.artifact.content_b64, validate=True)
        except ValueError as error:
            raise Fault(422, "exchange_invalid_encoding") from error
        if (
            len(payload) != item.size_bytes
            or base64.b64encode(payload).decode("ascii") != item.artifact.content_b64
            or sha256(payload).hexdigest() != item.artifact.sha256
        ):
            raise Fault(422, "exchange_artifact_pin_mismatch")
        try:
            if item.role == "geometry":
                _glb_envelope(payload)
            else:
                _json_object(payload)
        except (ValueError, RecursionError) as error:
            reason = (
                "exchange_invalid_glb_envelope"
                if item.role == "geometry"
                else "exchange_invalid_json_artifact"
            )
            raise Fault(422, reason) from error


def export_exchange(
    service: Service, token: str, scope: str, spec: SelectionManifest, target: Path
):
    """Snapshot selected canonical artifacts into a new transport file and return its pin."""

    def collect(records):
        _operator(records)
        if scope == spec.recipient_scope:
            raise Fault(422, "exchange_requires_distinct_scopes")
        items = []
        for selected in spec.items:
            row = records.read("artifacts", selected.artifact_id)
            records.principal.own(row["created_by"])
            if not 0 < row["size_bytes"] <= MAX_ITEM_BYTES:
                raise Fault(422, "exchange_input_limit")
            data, media = records.download(selected.artifact_id)
            items.append(
                ExchangeItem(
                    **selected.model_dump(),
                    size_bytes=len(data),
                    artifact=ArtifactUpload(
                        kind=row["kind"],
                        media_type=media,
                        sha256=row["sha256"],
                        content_b64=base64.b64encode(data).decode("ascii"),
                    ),
                )
            )
        packet = Packet(
            **spec.model_dump(exclude={"items"}),
            source_scope=records.scope,
            source_identity=records.identity,
            items=tuple(items),
        )
        _verify_items(packet)
        return packet.model_dump_json().encode("utf-8")

    payload = service.read(token, scope, collect, private=True)
    _write_new(target, payload)
    return {
        "export_id": spec.export_id,
        "sha256": sha256(payload).hexdigest(),
        "size_bytes": len(payload),
    }


def _record(records, operation: str, key: str):
    return records.connection.execute(
        """SELECT identity_id, fingerprint, response_json FROM idempotency
           WHERE scope_id = ? AND operation = ? AND key = ? LIMIT 1""",
        (records.scope, operation, key),
    ).fetchone()


def _verified_local(records, item: ExchangeItem, local_id: str):
    row = records.read("artifacts", local_id)
    if (
        row["sha256"] != item.artifact.sha256
        or row["size_bytes"] != item.size_bytes
        or row["kind"] != item.artifact.kind
        or row["media_type"] != item.artifact.media_type
    ):
        raise Fault(409, "exchange_local_pin_mismatch")
    records.download(local_id)
    return row


def _import_item(records, packet: Packet, item: ExchangeItem):
    # The scoped source ID is immutable across packets and independent of the receiving operator.
    key = f"{packet.source_scope}:{item.artifact_id}"
    fingerprint = sha256(
        canonical(
            {
                "source_identity": packet.source_identity,
                "code_revision": packet.code_revision,
                "cpu_lock_sha256": packet.cpu_lock_sha256,
                "browser_lock_sha256": packet.browser_lock_sha256,
                "item": item.model_dump(mode="json", exclude={"artifact"}),
                "artifact": item.artifact.model_dump(exclude={"content_b64"}),
            }
        ).encode("ascii")
    ).hexdigest()
    previous = _record(records, IMPORTED_ITEM, key)
    if previous is not None:
        if previous["identity_id"] != records.identity or previous["fingerprint"] != fingerprint:
            raise Fault(409, "exchange_artifact_conflict")
        return _verified_local(records, item, json.loads(previous["response_json"])["id"])["id"]
    row = records.upload(item.artifact.model_dump())
    records.connection.execute(
        "INSERT INTO idempotency VALUES (?, ?, ?, ?, ?, ?)",
        (
            records.scope,
            records.identity,
            IMPORTED_ITEM,
            key,
            fingerprint,
            canonical({"id": row["id"]}),
        ),
    )
    return row["id"]


def _quarantine(service: Service, digest: str | None, reason: str) -> None:
    service.store.ready()
    marker = service.settings.root / "quarantine" / f"exchange-{uuid4().hex}.json"
    _write_new(marker, canonical({"sha256": digest, "reason": reason}).encode("ascii"))


def import_exchange(
    service: Service,
    token: str,
    scope: str,
    source: Path,
    *,
    approved_digest: str,
    approved_sender: str,
    approved_source_scope: str,
):
    """Import a separately approved packet, leaving rejected source bytes in the operator inbox."""
    service.read(token, scope, _operator, private=True)
    digest = None
    try:
        if source.name.casefold().endswith(".pending"):
            raise Fault(422, "exchange_unpublished_input")
        raw = _bytes(source, MAX_PACKET_BYTES)
        digest = sha256(raw).hexdigest()
        if not re.fullmatch(r"[a-f0-9]{64}", approved_digest) or digest != approved_digest:
            raise Fault(422, "exchange_approval_digest_mismatch")
        try:
            packet = Packet.model_validate_json(raw)
        except ValidationError as error:
            raise Fault(422, "exchange_invalid_manifest") from error
        if packet.model_dump_json().encode("utf-8") != raw:
            raise Fault(422, "exchange_manifest_not_canonical")
        if (
            packet.recipient_scope != scope
            or packet.source_scope != approved_source_scope
            or packet.source_scope == scope
            or packet.source_identity != approved_sender
        ):
            raise Fault(403, "exchange_scope_or_sender_denied")
        _verify_items(packet)

        def receive(records):
            _operator(records)
            if _record(records, IMPORT, packet.export_id) is not None:
                raise Fault(409, "exchange_export_conflict")
            items = []
            for item in packet.items:
                local_id = _import_item(records, packet, item)
                items.append(
                    {
                        **item.model_dump(mode="json", exclude={"artifact"}),
                        "local_id": local_id,
                        "sha256": item.artifact.sha256,
                    }
                )
            manifest = packet.model_dump(mode="json", exclude={"items"})
            return {**manifest, "packet_sha256": digest, "items": items}

        def replay(records, receipt):
            _operator(records)
            for item, saved in zip(packet.items, receipt["items"], strict=True):
                _verified_local(records, item, saved["local_id"])
            return receipt

        return service.write(
            token,
            scope,
            IMPORT,
            packet.export_id,
            {"packet_sha256": digest},
            receive,
            private=True,
            replay=replay,
        )
    except Fault as error:
        _quarantine(service, digest, error.code)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export")
    export.add_argument("spec", type=Path)
    export.add_argument("packet", type=Path)
    receive = commands.add_parser("import")
    receive.add_argument("packet", type=Path)
    receive.add_argument("--sha256", required=True)
    receive.add_argument("--sender", required=True)
    receive.add_argument("--source-scope", required=True)
    args = parser.parse_args()
    if not os.environ.get("MENUAR_DATA_DIR"):
        parser.error("MENUAR_DATA_DIR must point to the independent local store")
    settings = Settings.from_environment()
    token = os.environ.get("MENUAR_ACCESS_TOKEN", "")
    try:
        service = Service(settings, prepare(settings))
        if args.command == "export":
            spec = SelectionManifest.model_validate_json(_bytes(args.spec, MAX_SPEC_BYTES))
            receipt = export_exchange(service, token, args.scope, spec, args.packet)
        else:
            receipt = import_exchange(
                service,
                token,
                args.scope,
                args.packet,
                approved_digest=args.sha256,
                approved_sender=args.sender,
                approved_source_scope=args.source_scope,
            )
    except Fault as error:
        parser.exit(1, f"{error.code}\n")
    except ValidationError:
        parser.exit(1, "exchange_invalid_specification\n")
    print(canonical(receipt))


if __name__ == "__main__":
    main()
