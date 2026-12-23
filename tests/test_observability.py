"""Project Control: health, telemetry, log, diagnosis, measurement and response protections."""

import json
import logging
import re
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import test_stage07
from fastapi.testclient import TestClient

from backend import diagnose, health, measured_run
from backend.app import create_app, prepare
from backend.diagnostics import CATALOG, explain, log_cause
from backend.level_generation import Generation
from backend.oplog import FILE, MAX_BYTES, LogFile, OperationalLog, entry, read_entries, redact
from backend.security import HEADERS, local_host
from backend.settings import Settings
from backend.telemetry import (
    MAX_KEYS,
    Requests,
    Sampler,
    Storage,
    folder_size,
    percentile,
    response_code,
)
from frontend.catalog import Platform

ENDPOINT = "/api/v1/workspace/control/observability"
ROOT = Path(__file__).resolve().parents[1]


class LogTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def test_secrets_home_paths_and_exception_messages_are_not_written(self):
        token = "Zx9_" * 11
        log = OperationalLog(self.root)
        log.open()
        try:
            logger = logging.getLogger("menuar.test")
            logger.warning("Authorization: Bearer %s in %s", token, Path.home() / "photo.jpg")
            try:
                raise ValueError(f"private value {token}")
            except ValueError:
                logger.exception("step failed")
        finally:
            log.close()
        text = (self.root / "logs" / FILE).read_text("utf-8")
        for private in (token, "private value", str(Path.home()), Path.home().as_posix()):
            self.assertNotIn(private, text)
        first, second = read_entries(self.root / "logs")
        self.assertIn("[redacted]", first["message"])
        self.assertEqual(second["exception_type"], "ValueError")
        self.assertRegex(second["frames"][-1], r"^tests/test_observability\.py:\d+ test_secrets")
        self.assertEqual(redact('{"token": "abc", "n": 1}'), '{"token": "[redacted]", "n": 1}')

    def test_structured_events_keep_fields_but_cannot_replace_the_envelope(self):
        record = logging.LogRecord(
            "menuar.x", logging.INFO, "", 0, '{"event":"e","level":"fake","n":3}', (), None
        )
        value = entry(record)
        self.assertEqual((value["event"], value["level"], value["n"]), ("e", "INFO", 3))

    def test_file_rotates_and_close_releases_handlers(self):
        before = list(logging.getLogger("menuar").handlers)
        log = OperationalLog(self.root)
        log.open()
        self.assertGreater(len(logging.getLogger("menuar").handlers), len(before))
        with patch.object(log.file, "maxBytes", 2000):
            for number in range(60):
                logging.getLogger("menuar.test").info("entry %d", number)
        log.close()
        self.assertEqual(logging.getLogger("menuar").handlers, before)
        files = sorted(path.name for path in (self.root / "logs").iterdir())
        self.assertEqual(files, [FILE, *(f"{FILE}.{n}" for n in range(1, 5))])
        self.assertEqual(list(read_entries(self.root / "logs"))[-1]["message"], "entry 59")
        self.assertLess(MAX_BYTES * 5, 11 * 2**20)

    def test_blocked_rotation_keeps_logging_and_write_errors_are_counted(self):
        handler = LogFile(self.root / FILE)
        self.addCleanup(handler.close)
        handler.maxBytes = 1
        record = logging.LogRecord("menuar", logging.INFO, "", 0, "x", (), None)
        with patch.object(handler, "rotate", side_effect=PermissionError):
            handler.handle(record)
            handler.handle(record)
        self.assertEqual(handler.dropped, 0)
        self.assertEqual(len((self.root / FILE).read_text("utf-8").splitlines()), 2)
        with patch.object(handler, "format", side_effect=OSError):
            handler.handle(record)
        self.assertEqual(handler.dropped, 1)

    def test_unwritable_log_folder_keeps_the_server_running(self):
        (self.root / "logs").write_text("a file, not a folder", "ascii")
        log = OperationalLog(self.root)
        log.open()
        self.addCleanup(log.close)
        self.assertIsNone(log.file)
        logging.getLogger("menuar.test").error("kept in memory")
        self.assertEqual(log.problems.recent(5)[0]["message"], "kept in memory")


class DiagnosisTests(unittest.TestCase):
    def test_every_code_has_a_cause_and_step_and_unknown_codes_stay_unknown(self):
        for code, (cause, action) in CATALOG.items():
            with self.subTest(code=code):
                self.assertTrue(cause.endswith(".") and action.endswith("."))
        self.assertFalse(explain("made_up")["known"])

    def test_generation_and_shared_server_codes_are_explained(self):
        generation = (ROOT / "backend" / "level_generation.py").read_text("utf-8")
        codes = set(re.findall(r'reason="([a-z_]+)"', generation))
        self.assertGreaterEqual(len(codes), 4)
        app = (ROOT / "backend" / "app.py").read_text("utf-8")
        codes |= set(re.findall(r'error_response\(\d+, "([a-z_]+)"', app))
        access = (ROOT / "frontend" / "access.py").read_text("utf-8")
        codes |= set(re.findall(r'Fault\(\d+, "(workspace_[a-z_]+)"', access))
        self.assertEqual(codes - set(CATALOG) - {"workspace_grant_forbidden"}, set())

    def test_engine_log_causes_are_recognised_from_the_tail_only(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "engine.log"
            for text, expected in (
                ("ModuleNotFoundError: No module named 'pycolmap'", "engine_package_missing"),
                ("std::bad_alloc", "engine_out_of_memory"),
                ("OSError: [Errno 28] No space left on device", "engine_disk_full"),
                ("PermissionError: [WinError 5] Access is denied", "engine_access_denied"),
                ("something else", None),
                ("MemoryError\n" + "x" * 40_000, None),
            ):
                path.write_text(text, "utf-8")
                self.assertEqual(log_cause(path), expected, text[:40])
            self.assertIsNone(log_cause(Path(folder) / "absent"))


class TelemetryTests(unittest.TestCase):
    def test_percentiles_are_recorded_values(self):
        self.assertIsNone(percentile([], 0.5))
        self.assertEqual(percentile([4, 1, 3, 2], 0.5), 2)
        self.assertEqual(percentile(list(range(1, 101)), 0.95), 95)

    def test_requests_group_by_route_and_stay_bounded(self):
        requests = Requests()
        for number in range(MAX_KEYS + 20):
            requests.begin()
            requests.end(f"GET /{number}", 500 if number == 3 else 200, number, None)
        rows = requests.routes()
        self.assertEqual(len(rows), MAX_KEYS + 1)
        self.assertEqual(next(r["count"] for r in rows if r["route"] == "(other)"), 20)
        self.assertEqual((requests.active, requests.total), (0, MAX_KEYS + 20))
        self.assertEqual(requests.errors()[0]["code"], "http_500")

    def test_error_code_parsing_ignores_other_bodies(self):
        self.assertEqual(response_code(b'{"error":{"code":"not_found"}}'), "not_found")
        for body in (b"", b"[]", b"<html>", b'{"error":{"code":5}}', b'{"error":null}'):
            self.assertIsNone(response_code(body))

    def test_sampler_measures_this_process_and_stops(self):
        sampler = Sampler(Path("."), seconds=0.05)
        sampler.start()
        deadline = 200
        total = 0
        while len(sampler.history()) < 3 and deadline:
            total += sum(range(200_000))
            deadline -= 1
        sampler.stop()
        self.assertFalse(sampler._thread.is_alive())
        history = sampler.history()
        self.assertGreaterEqual(len(history), 3)
        self.assertIsNone(history[0]["process_cpu_percent"])
        last = history[-1]
        self.assertGreater(last["process_rss_bytes"], 2**20)
        self.assertGreater(last["free_storage_bytes"], 0)
        self.assertTrue(0 < last["host_memory_percent"] < 100)
        self.assertTrue(0 <= last["process_cpu_percent"] <= 100)

    def test_unavailable_readings_stay_unknown(self):
        with (
            patch("backend.telemetry.host_memory", return_value=None),
            patch("backend.telemetry.host_cpu_times", return_value=None),
            patch("backend.telemetry.process_rss", return_value=None),
            patch("backend.telemetry.disk_usage", side_effect=OSError),
        ):
            value = Sampler(Path(".")).sample()
        self.assertEqual({v for k, v in value.items() if k != "at"}, {None})

    def test_storage_counts_files_and_marks_incomplete_walks(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "blobs" / "deep").mkdir(parents=True)
            (root / "blobs" / "a").write_bytes(b"12345")
            (root / "blobs" / "deep" / "b").write_bytes(b"123")
            (root / "db").write_bytes(b"1")
            rows = {row["area"]: row for row in Storage(root, root / "db").read()}
            self.assertEqual((rows["blobs"]["bytes"], rows["blobs"]["files"]), (8, 2))
            self.assertEqual((rows["database"]["bytes"], rows["logs"]["bytes"]), (1, 0))
            self.assertFalse(folder_size(root / "blobs", 0)["complete"])


class HealthTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def test_database_states(self):
        settings = Settings(self.root / "store")
        self.assertEqual(health.database(settings.database)["problem"]["code"], "not_ready")
        prepare(settings)
        self.assertEqual(health.database(settings.database)["status"], "ok")
        with closing(sqlite3.connect(settings.database)) as connection:
            connection.execute("INSERT INTO schema_migrations(version, sha256) VALUES (99, 'x')")
            connection.commit()
        broken = health.database(settings.database)
        self.assertEqual(
            (broken["status"], broken["problem"]["code"]), ("failed", "schema_mismatch")
        )
        damaged = self.root / "damaged.sqlite3"
        damaged.write_bytes(b"not a database file" * 200)
        self.assertEqual(health.database(damaged)["problem"]["code"], "database_corrupt")

    def test_pins_come_from_the_project_and_package_drift_is_reported(self):
        pins = health.pins()
        self.assertTrue(set(health.PACKAGES) <= set(pins))
        with patch("backend.health.version", return_value="0.0.1"):
            rows = health.packages()
        self.assertEqual({row["status"] for row in rows}, {"degraded"})
        self.assertEqual(rows[0]["problem"]["code"], "package_version")

    def test_engines_never_report_held_or_missing_work_as_healthy(self):
        ready = [{"id": name, "status": "ok"} for name in health.PACKAGES]
        rows = {row["id"]: row for row in health.engines(ready)}
        self.assertEqual(len(rows), 8)
        for ident in ("E04", "E07", "E08"):
            self.assertEqual(rows[ident]["status"], "not_available")
        self.assertEqual(rows["E03"]["status"], "ok")
        missing = [
            r | {"status": "missing"} if r["id"] in ("torch", "xatlas") else r for r in ready
        ]
        rows = {row["id"]: row for row in health.engines(missing)}
        self.assertEqual(rows["E01"]["status"], "failed")
        self.assertEqual(rows["E05"]["status"], "ok")
        only = [r | {"status": "missing"} if r["id"] == "xatlas" else r for r in ready]
        rows = {row["id"]: row for row in health.engines(only)}
        self.assertEqual((rows["E03"]["status"], rows["E02"]["status"]), ("degraded", "ok"))
        self.assertEqual(health.engines(ready, self.root / "absent.json"), [])

    def test_disk_and_memory_thresholds(self):
        for free, expected in ((50, "ok"), (3, "degraded"), (0.5, "failed")):
            usage = SimpleNamespace(free=free * health.GIB, total=100 * health.GIB)
            with patch("backend.health.disk_usage", return_value=usage):
                self.assertEqual(health.disk(self.root)["status"], expected)
        for available, expected in ((50, "ok"), (5, "degraded")):
            with patch("backend.health.host_memory", return_value=(100, available)):
                self.assertEqual(health.memory()["status"], expected)
        with patch("backend.health.host_memory", return_value=None):
            self.assertEqual(health.memory()["status"], "unknown")

    def test_run_summary_counts_reasons_without_identifiers(self):
        records = (
            {"status": "succeeded", "elapsed_seconds": 10.0,
             "resources": {"cpu_seconds": 18.0, "peak_rss_bytes": 1000}},
            {"status": "failed", "reason": "processing_failed", "cause": "engine_out_of_memory",
             "elapsed_seconds": 4.0},
            {"status": "processing"},
        )  # fmt: skip
        idents = [uuid4().hex for _ in records]
        for ident, record in zip(idents, records, strict=True):
            folder = self.root / "generation" / "level" / ident
            folder.mkdir(parents=True)
            (folder / "run.json").write_text(json.dumps(record), "utf-8")
        bad = self.root / "generation" / "level" / uuid4().hex
        bad.mkdir()
        (bad / "run.json").write_text("{", "utf-8")
        value = health.runs(self.root)
        self.assertEqual(
            value["outcomes"], {"succeeded": 1, "failed": 1, "interrupted": 1, "unreadable": 1}
        )
        self.assertEqual((value["median_seconds"], value["max_peak_rss_bytes"]), (7.0, 1000))
        self.assertEqual(
            {item["code"] for item in value["failures"]}, {"engine_out_of_memory", "interrupted"}
        )
        self.assertFalse(any(ident in json.dumps(value) for ident in idents))
        self.assertEqual(health.runs(self.root, idents[2])["outcomes"]["processing"], 1)


class MeasuredRunTests(unittest.TestCase):
    def test_measures_the_module_process_and_keeps_its_arguments_and_exit_code(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "work.py").write_text(
                "import sys\nx = bytearray(80 * 2**20)\nsum(range(4_000_000))\n"
                "print(sys.argv[1:], __name__)\nraise SystemExit(2)\n",
                "ascii",
            )
            receipt = root / "resources.json"
            done = subprocess.run(
                [sys.executable, "-m", "backend.measured_run", str(receipt), "work", "a", "--b"],
                cwd=ROOT,
                env={**__import__("os").environ, "PYTHONPATH": folder},
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertEqual(done.returncode, 2, done.stderr)
            self.assertEqual(done.stdout.strip(), "['a', '--b'] __main__")
            value = measured_run.read(receipt)
            self.assertGreater(value["peak_rss_bytes"], 80 * 2**20)
            self.assertGreater(value["cpu_seconds"], 0)
            self.assertIsNone(measured_run.read(root / "absent"))

    def test_generation_receipt_records_resources_and_cause(self):
        with TemporaryDirectory() as folder:
            store = Generation(Path(folder))
            run_id = uuid4()
            directory = store.directory(run_id)
            directory.mkdir(parents=True)

            def engine(command, stdout, stdin, **_):
                # An inherited stdin that the launcher is reading blocks Python startup on Windows.
                self.assertEqual(stdin, subprocess.DEVNULL)
                self.assertEqual(command[1:3], ["-m", "backend.measured_run"])
                self.assertEqual(command[4:6], ["scripts.engines", "sfm"])
                Path(command[3]).write_text('{"cpu_seconds": 1.5, "peak_rss_bytes": 7}', "ascii")
                stdout.write(b"MemoryError")
                return SimpleNamespace(returncode=1)

            store.lock.acquire()
            store.current = run_id
            with (
                patch("backend.level_generation.subprocess.run", side_effect=engine),
                self.assertLogs(level="INFO") as logs,
            ):
                store.run(run_id, {"id": run_id.hex, "status": "processing"})
            receipt = store.read(run_id)
            self.assertEqual(
                (receipt["reason"], receipt["cause"]), ("processing_failed", "engine_out_of_memory")
            )
            self.assertEqual(receipt["resources"]["cpu_seconds"], 1.5)
            self.assertFalse(store.lock.locked())
            self.assertTrue(any("generation_finished" in line for line in logs.output))


class ProjectControlTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_stage07.WorkspaceTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.client = self.fixture.client

    def snapshot(self):
        response = self.client.get(ENDPOINT)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_only_the_control_page_reads_the_snapshot(self):
        self.assertEqual(self.client.get(ENDPOINT).status_code, 409)
        self.fixture.bind(Platform.RESEARCH)
        self.assertEqual(self.client.get(ENDPOINT).status_code, 409)
        self.fixture.bind(Platform.CONTROL)
        value = self.snapshot()
        self.assertEqual(
            [row["id"] for row in value["services"]],
            ["database", "artifacts", "access", "log", "generation", "phone", "disk", "memory"],
        )
        self.assertEqual(len(value["engines"]), 8)
        self.assertTrue(value["samples"])
        self.assertEqual(self.client.post(ENDPOINT, json={}).status_code, 405)

    def test_snapshot_has_no_scopes_tokens_labels_paths_or_request_ids(self):
        writer, token = self.fixture.writers[Platform.CONTROL]
        ident = self.fixture.session((writer, token), "private-label")
        missing = self.client.get(
            f"/api/v1/scopes/{writer.scope}/sessions/{uuid4().hex}",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(missing.status_code, 404)
        self.fixture.bind(Platform.CONTROL)
        value = self.snapshot()
        text = json.dumps(value)
        root = str(self.fixture.settings.root)
        for private in (
            writer.scope, writer.identity, token, ident, "private-label",
            missing.headers["x-request-id"], root, json.dumps(root)[1:-1],
        ):  # fmt: skip
            self.assertNotIn(private, text)
        error = next(row for row in value["errors"] if row["code"] == "not_found")
        self.assertEqual(error["route"], "GET /api/v1/scopes/{scope_id}/sessions/{session_id}")
        self.assertTrue(error["cause"])

    def test_unhandled_exception_is_explained_and_found_by_request_id(self):
        self.fixture.bind(Platform.CONTROL)
        client = TestClient(
            self.fixture.app,
            base_url=test_stage07.ORIGIN,
            client=test_stage07.PEER,
            headers=self.client.headers,
            raise_server_exceptions=False,
        )
        with patch("frontend.routes.describe_operations", side_effect=KeyError("private-key")):
            failed = client.get("/api/v1/workspace/control/operations")
        self.assertEqual(failed.status_code, 500)
        for name, expected in HEADERS.items():
            self.assertEqual(failed.headers[name.decode()], expected.decode())
        value = self.snapshot()
        self.assertEqual(value["status"], "failed")
        self.assertTrue(any("internal_error" in row["detail"] for row in value["attention"]))
        logged = next(row for row in value["log"] if row["event"] == "unhandled_exception")
        self.assertEqual(logged["exception_type"], "KeyError")
        request_id = failed.headers["x-request-id"]
        self.assertNotIn(request_id, json.dumps(value))
        entries = diagnose.log_entries(self.fixture.settings.root, request_id, 10)
        found = next(row for row in entries if row["event"] == "unhandled_exception")
        self.assertEqual(found["problem"]["code"], "internal_error")
        self.assertNotIn("private-key", json.dumps(entries))

    def test_health_failures_reach_the_dashboard_with_a_cause(self):
        self.fixture.bind(Platform.CONTROL)
        with patch.object(type(self.fixture.app.state.service.store), "ready", side_effect=OSError):
            value = self.snapshot()
        row = next(row for row in value["attention"] if row["source"] == "Artifact store")
        self.assertEqual((value["status"], row["status"]), ("failed", "failed"))
        with patch("backend.health.memory", side_effect=RuntimeError):
            value = self.snapshot()
        states = {row["id"]: row["status"] for row in value["services"]}
        self.assertEqual((states["memory"], states["database"]), ("unknown", "ok"))

    def test_every_response_has_browser_protections_and_pages_keep_their_policy(self):
        for path in ("/health/live", "/workspace-static/api.js", "/missing", "/openapi.json"):
            response = self.client.get(path)
            for name, expected in HEADERS.items():
                self.assertEqual(response.headers.get_list(name.decode()), [expected.decode()])
        page = self.client.get("/control/project-control")
        self.assertIn("script-src 'self'", page.headers["content-security-policy"])
        self.assertEqual(len(page.headers.get_list("content-security-policy")), 1)
        self.assertIn("data-observability", page.text)

    def test_foreign_hosts_and_long_targets_are_refused_before_routing(self):
        for path in ("/health/ready", "/openapi.json", "/api/v1/contracts/e01.input"):
            refused = self.client.get(path, headers={"Host": "attacker.example:8000"})
            self.assertEqual(refused.status_code, 403)
            self.assertEqual(refused.json()["error"]["code"], "host_not_allowed")
        long = self.client.get("/health/live?" + "a" * 9000)
        self.assertEqual(
            (long.status_code, long.json()["error"]["code"]), (414, "request_target_too_long")
        )
        self.assertEqual(self.client.get("/health/live").status_code, 200)
        for host in (b"127.0.0.1", b"localhost:9", b"[::1]:8765"):
            self.assertTrue(local_host(host), host)
        for host in (
            b"",
            b"127.0.0.1.evil.example",
            b"evil@127.0.0.1",
            b"127.0.0.1/x",
            b"a:b",
            b"\xff",
        ):
            self.assertFalse(local_host(host), host)

    def test_api_without_a_local_origin_keeps_accepting_its_host(self):
        app = create_app(Settings(self.fixture.settings.root))
        with TestClient(app, base_url="http://service.internal") as client:
            self.assertEqual(client.get("/health/ready").status_code, 200)


class DiagnoseCommandTests(unittest.TestCase):
    def run_command(self, *args):
        with patch("sys.stdout", new_callable=StringIO) as output:
            code = diagnose.main(list(args))
        return code, output.getvalue()

    def test_reports_a_damaged_store_and_does_not_create_a_missing_one(self):
        with TemporaryDirectory() as folder:
            state = Path(folder) / "state"
            code, text = self.run_command("--state", str(state), "--json")
            self.assertFalse(state.exists())
            self.assertEqual(json.loads(text)["services"][0]["status"], "off")
            state.mkdir()
            (state / "menuar.sqlite3").write_bytes(b"damaged" * 500)
            code, text = self.run_command("--state", str(state))
            self.assertEqual(code, 1)
            self.assertIn("SQLite reported damage", text)
            code, text = self.run_command("--state", str(state), "--errors")
            self.assertEqual((code, text.strip()), (0, "Nothing logged for this search."))


if __name__ == "__main__":
    unittest.main()
