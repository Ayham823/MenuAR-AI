"""Cross-platform host contract. Linux CI separately runs both actual images."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import container_bridge as bridge
from scripts.probe_workspace import check_sources

IMAGE = "sha256:" + "a" * 64


class DockerRuntimeTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.data = self.root / "local data"
        self.mount = {
            "type": "bind",
            "source": str(self.data),
            "target": "/deliveries",
            "read_only": True,
        }
        self.config = {
            "name": "dev02",
            "volumes": {"workspace-data": {"name": "dev02_workspace-data"}},
            "services": {"workspace": {"image": "demo:local", "volumes": [self.mount]}},
        }
        self.receipt = self.root / ".local/docker/dev02.id"
        self.calls = []

    def run_docker(self, cmd, **kwargs):
        self.assertTrue(kwargs["check"])
        self.calls.append(cmd)
        if cmd[1:3] == ["compose", "config"]:
            return Mock(stdout=json.dumps(self.config))
        if cmd[1:3] == ["compose", "ps"]:
            return Mock(stdout="cid")
        return Mock(stdout=IMAGE)

    def start(self, build):
        with (
            patch.object(bridge, "ROOT", self.root),
            patch.object(subprocess, "run", side_effect=self.run_docker),
        ):
            bridge.start_workspace(build)

    def test_offline_start_uses_only_prepared_image_and_preserves_outputs(self):
        self.start(True)
        self.assertEqual(self.receipt.read_text().strip(), IMAGE)
        output = self.data / "runs" / "existing"
        output.write_text("saved")
        self.calls.clear()
        self.start(False)
        self.assertEqual(output.read_text(), "saved")
        self.assertIn(
            [
                "docker",
                "compose",
                "up",
                "--no-build",
                "--pull",
                "never",
                "--detach",
                "--wait",
                "workspace",
            ],
            self.calls,
        )
        self.assertFalse(any("build" in c or "pull" in c for c in self.calls))

    def test_offline_rejects_missing_receipt_or_changed_image_before_start(self):
        with self.assertRaisesRegex(ValueError, "--start"):
            self.start(False)
        self.start(True)
        self.receipt.write_text("sha256:" + "b" * 64)
        self.calls.clear()
        with self.assertRaisesRegex(ValueError, "changed"):
            self.start(False)
        self.assertFalse(any("up" in c for c in self.calls))

    def test_missing_delivery_mount_is_not_recreated_offline(self):
        self.start(True)
        self.data.rename(self.root / "moved")
        with self.assertRaisesRegex(ValueError, "missing"):
            self.start(False)
        self.assertFalse(self.data.exists())

    def test_reject_writable_delivery_or_linked_runs(self):
        self.mount["read_only"] = False
        with self.assertRaisesRegex(ValueError, "read-only"):
            self.start(True)
        self.mount["read_only"] = True
        self.data.mkdir()
        try:
            (self.data / "runs").symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest("Directory symlinks unavailable")
        with self.assertRaisesRegex(ValueError, "links"):
            self.start(True)

    def test_missing_volume_blocks_offline_start_before_compose_can_create_it(self):
        self.start(True)
        self.calls.clear()
        run = self.run_docker

        def missing(cmd, **kwargs):
            if cmd[1:3] == ["volume", "inspect"]:
                raise subprocess.CalledProcessError(1, cmd)
            return run(cmd, **kwargs)

        with (
            patch.object(self, "run_docker", missing),
            self.assertRaises(subprocess.CalledProcessError),
        ):
            self.start(False)
        self.assertFalse(any("up" in c for c in self.calls))

    def test_invalid_image_id_is_never_saved(self):
        with patch.object(subprocess, "run", return_value=Mock(stdout="invalid")):
            with self.assertRaises(ValueError):
                bridge.image_id("demo:local")

    def test_reports_are_explicitly_allowed_and_checked(self):
        root = Path(__file__).resolve().parents[1]
        rules = (root / ".dockerignore").read_text().splitlines()
        reports = [f.relative_to(root).as_posix() for f in (root / "evaluation").glob("*/*.json")]
        self.assertTrue(reports)
        for path in reports:
            folder = path.rpartition("/")[0]
            self.assertTrue({"!" + path, f"!{folder}/*.json"} & set(rules), path)
        check_sources("".join(f"<code>{path}</code>" for path in reports))
        with self.assertRaisesRegex(RuntimeError, "Missing source"):
            check_sources("".join(f"<code>{path}</code>" for path in reports[1:]))
