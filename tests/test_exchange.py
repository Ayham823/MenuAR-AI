"""Regression checks for scoped, idempotent synthetic exchange."""

import base64
import json
import subprocess
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.access import Principal, provision
from backend.app import prepare
from backend.database import transaction
from backend.errors import Fault
from backend.exchange import (
    Packet,
    Selection,
    SelectionManifest,
    SourcePin,
    export_exchange,
    import_exchange,
)
from backend.services import Service
from backend.settings import Settings

SENDER = "1" * 32
SOURCE = "2" * 32
RECIPIENT = "3" * 32
RECEIVERS = {"4" * 32: "b" * 32, "5" * 32: "c" * 32}
TOKEN = "a" * 32
DATA = b'{"origin":"authored synthetic fixture","version":1}'
EXPORT_ID = "6" * 32


def make_service(path, scope, grants):
    settings = Settings(path)
    service = Service(settings, prepare(settings))
    with transaction(settings.database, write=True) as connection:
        for identity, token, role in grants:
            provision(
                connection, Principal(identity, scope, "research", "development", role), token
            )
    return service


def grant_writer(service, scope, token, key, data):
    command = {
        "kind": "manifest",
        "media_type": "application/json",
        "sha256": sha256(data).hexdigest(),
        "content_b64": base64.b64encode(data).decode("ascii"),
    }
    return service.write(token, scope, "test_exchange", key, command, lambda r: r.upload(command))


class ExchangeTests(unittest.TestCase):
    def setUp(self):
        fixture = TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        self.directory = Path(fixture.name)
        self.source = make_service(self.directory / "source", SOURCE, [(SENDER, TOKEN, "operator")])
        self.receiver = make_service(
            self.directory / "receiver",
            RECIPIENT,
            [(identity, token, "operator") for identity, token in RECEIVERS.items()]
            + [("7" * 32, "d" * 32, "reader")],
        )
        row = grant_writer(self.source, SOURCE, TOKEN, "first", DATA)
        self.pin = SourcePin(role="dataset_reference", identifier="synthetic-v1", sha256="8" * 64)
        self.spec = SelectionManifest(
            export_id=EXPORT_ID,
            recipient_scope=RECIPIENT,
            code_revision="9" * 40,
            cpu_lock_sha256="a" * 64,
            browser_lock_sha256="b" * 64,
            purpose="synthetic_development",
            rights="reviewed_synthetic_exchange",
            items=(Selection(artifact_id=row["id"], role="manifest", lineage=(self.pin,)),),
        )
        self.path = self.directory / "packet.json"
        self.approval = export_exchange(self.source, TOKEN, SOURCE, self.spec, self.path)
        self.operator = RECEIVERS["4" * 32]

    def receive(self, service=None, path=None, token=None, **kwargs):
        path = path or self.path
        approval = {
            "approved_digest": self.approval["sha256"],
            "approved_sender": SENDER,
            "approved_source_scope": SOURCE,
        }
        approval.update(kwargs)
        return import_exchange(
            service or self.receiver, token or self.operator, RECIPIENT, path, **approval
        )

    def change_packet(self, mutate, name="changed.json"):
        packet = json.loads(self.path.read_bytes())
        mutate(packet)
        path = self.directory / name
        raw = Packet.model_validate_json(json.dumps(packet)).model_dump_json().encode()
        path.write_bytes(raw)
        return path, sha256(raw).hexdigest()

    def blob_count(self, service=None):
        with transaction((service or self.receiver).settings.database) as connection:
            return connection.execute("SELECT count(*) FROM artifacts").fetchone()[0]

    def test_import_replays_and_restores_to_new_local_root(self):
        receipt = self.receive()
        self.assertEqual(self.receive(), receipt)
        self.assertEqual(self.blob_count(), 1)
        imported = receipt["items"][0]
        self.assertEqual(imported["lineage"], [self.pin.model_dump()])
        self.assertEqual(imported["sha256"], sha256(DATA).hexdigest())
        self.assertEqual(receipt["source_scope"], SOURCE)
        self.assertNotEqual(imported["local_id"], imported["artifact_id"])
        self.assertEqual(
            self.receiver.read(
                self.operator, RECIPIENT, lambda r: r.download(imported["local_id"])
            )[0],
            DATA,
        )
        restore_root = self.directory / "fresh"
        self.assertFalse(restore_root.exists())
        fresh = make_service(restore_root, RECIPIENT, [("4" * 32, self.operator, "operator")])
        restored = self.receive(service=fresh)["items"][0]
        self.assertEqual(restored["sha256"], imported["sha256"])
        self.assertEqual(restored["lineage"], imported["lineage"])
        self.assertEqual(
            fresh.read(self.operator, RECIPIENT, lambda r: r.download(restored["local_id"]))[0],
            DATA,
        )

    def test_same_host_bidirectional_exchange_keeps_stores_independent(self):
        operator_id = "4" * 32
        row = grant_writer(self.receiver, RECIPIENT, self.operator, "back", DATA)
        outgoing = self.spec.model_copy(
            update={
                "export_id": "e" * 32,
                "recipient_scope": SOURCE,
                "items": (Selection(artifact_id=row["id"], role="manifest", lineage=(self.pin,)),),
            }
        )
        path = self.directory / "return.json"
        approval = export_exchange(self.receiver, self.operator, RECIPIENT, outgoing, path)
        self.receive()
        result = import_exchange(
            self.source,
            TOKEN,
            SOURCE,
            path,
            approved_digest=approval["sha256"],
            approved_sender=operator_id,
            approved_source_scope=RECIPIENT,
        )
        self.assertEqual(result["items"][0]["lineage"], [self.pin.model_dump()])
        self.assertEqual(result["items"][0]["sha256"], self.receive()["items"][0]["sha256"])
        self.assertEqual(self.blob_count(), 2)
        self.assertEqual(self.blob_count(self.source), 2)

    def test_reader_wrong_sender_and_other_operator_are_denied(self):
        with self.assertRaisesRegex(Fault, "forbidden"):
            self.receive(token="d" * 32)
        self.assertEqual(list((self.receiver.settings.root / "quarantine").iterdir()), [])
        with self.assertRaisesRegex(Fault, "exchange_scope_or_sender_denied"):
            self.receive(approved_sender="f" * 32)
        with self.assertRaisesRegex(Fault, "exchange_scope_or_sender_denied"):
            self.receive(approved_source_scope="f" * 32)
        self.receive()
        with self.assertRaisesRegex(Fault, "exchange_export_conflict"):
            self.receive(token=RECEIVERS["5" * 32])
        self.assertEqual(self.blob_count(), 1)

    def test_tampering_and_duplicate_items_are_quarantined(self):
        with self.assertRaisesRegex(Fault, "exchange_approval_digest_mismatch"):
            self.receive(approved_digest="0" * 64)
        bad, digest = self.change_packet(lambda p: p["items"][0].update(size_bytes=1))
        with self.assertRaisesRegex(Fault, "exchange_artifact_pin_mismatch"):
            self.receive(path=bad, approved_digest=digest)
        duplicate = self.directory / "duplicate.json"
        packet = json.loads(self.path.read_bytes())
        packet["items"] *= 2
        raw = Packet.model_validate_json(json.dumps(packet)).model_dump_json().encode()
        duplicate.write_bytes(raw)
        with self.assertRaisesRegex(Fault, "exchange_duplicate_item"):
            self.receive(path=duplicate, approved_digest=sha256(raw).hexdigest())
        markers = list((self.receiver.settings.root / "quarantine").glob("exchange-*.json"))
        self.assertEqual(len(markers), 3)
        self.assertEqual(self.blob_count(), 0)

    def test_artifact_duplicate_and_conflicts_across_manifests(self):
        first = self.receive()
        newer = self.spec.model_copy(update={"export_id": "e" * 32})
        path = self.directory / "another.json"
        approved = export_exchange(self.source, TOKEN, SOURCE, newer, path)
        again = self.receive(path=path, approved_digest=approved["sha256"])
        self.assertEqual(again["items"][0]["local_id"], first["items"][0]["local_id"])
        conflict, digest = self.change_packet(lambda p: p.update(code_revision="f" * 40))
        with self.assertRaisesRegex(Fault, "idempotency_conflict"):
            self.receive(path=conflict, approved_digest=digest)

        def repin(packet):
            packet["export_id"] = "f" * 32
            packet["items"][0]["lineage"][0]["sha256"] = "f" * 64

        conflict, digest = self.change_packet(repin, "repinned.json")
        with self.assertRaisesRegex(Fault, "exchange_artifact_conflict"):
            self.receive(path=conflict, approved_digest=digest)
        self.assertEqual(self.blob_count(), 1)

    def test_replay_rechecks_local_contents_and_export_refuses_overwrite(self):
        imported = self.receive()["items"][0]
        blob = self.receiver.settings.root / "blobs" / imported["local_id"]
        blob.write_bytes(b"changed")
        with self.assertRaisesRegex(Fault, "artifact_unavailable"):
            self.receive()
        with self.assertRaisesRegex(Fault, "exchange_output_exists"):
            export_exchange(self.source, TOKEN, SOURCE, self.spec, self.path)
        self.assertEqual(sha256(self.path.read_bytes()).hexdigest(), self.approval["sha256"])

    def test_synthetic_glb_and_metadata_use_distinct_role_pins(self):
        # Empty authored scene with a GLB v2 JSON chunk.
        scene = b'{"asset":{"version":"2.0"}} '
        scene += b" " * (-len(scene) % 4)
        data = (
            b"glTF"
            + (2).to_bytes(4, "little")
            + (20 + len(scene)).to_bytes(4, "little")
            + len(scene).to_bytes(4, "little")
            + b"JSON"
            + scene
        )
        command = {
            "kind": "reconstruction",
            "media_type": "model/gltf-binary",
            "sha256": sha256(data).hexdigest(),
            "content_b64": base64.b64encode(data).decode("ascii"),
        }
        row = self.source.write(
            TOKEN, SOURCE, "test_exchange", "geometry", command, lambda r: r.upload(command)
        )
        selections = self.spec.items + (
            Selection(artifact_id=row["id"], role="geometry", lineage=(self.pin,)),
        )
        spec = self.spec.model_copy(update={"items": selections})
        path = self.directory / "geometry.json"
        approval = export_exchange(self.source, TOKEN, SOURCE, spec, path)
        receipt = self.receive(path=path, approved_digest=approval["sha256"])
        self.assertEqual(
            [(i["role"], i["size_bytes"]) for i in receipt["items"]],
            [("manifest", len(DATA)), ("geometry", len(data))],
        )
        self.assertEqual(receipt["items"][1]["sha256"], command["sha256"])
        self.assertEqual(self.blob_count(), 2)

    def test_git_ignores_only_local_database_and_archive_patterns(self):
        repo = Path(__file__).resolve().parents[1]
        positives = [
            "menuar.sqlite3-wal",
            "menuar.sqlite3-shm",
            "menuar.sqlite3-journal",
            "tests/sample.sqlite-wal",
            "sandbox/database.db-shm",
            "MenuAR-AI_COMPLETE_BACKUP_2026-12-04.7z",
            "PRIVATE-WORKSPACE.7z",
            "MenuAR-AI-legacy-stage02.tar",
            ".local/packet.json",
        ]
        negatives = [
            "docs/archive-fixture.7z",
            "docs/example.sqlite3-wal.md",
            "docs/MenuAR-AI_COMPLETE_BACKUP_fixture.7z",
            "docs/artifact-manifest.json",
            "backend/exchange.py",
        ]
        git = subprocess.run(
            ["git", "check-ignore", "--no-index", "--stdin"],
            cwd=repo,
            input=("\n".join(positives + negatives) + "\n").encode("ascii"),
            capture_output=True,
            check=True,
        )
        self.assertEqual(git.stdout.decode("ascii").splitlines(), positives)
