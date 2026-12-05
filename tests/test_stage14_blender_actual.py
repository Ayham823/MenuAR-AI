"""Evidence for bounded PNG decoding and durable, cumulative attempt accounting."""

import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from backend.blender_authority import AttemptLedger
from backend.blender_runtime import aggregate_bytes
from training.blender_png import SIGNATURE, decode_rgb
from training.records import ResearchError


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png(compressed):
    return (
        SIGNATURE
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 1, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", compressed)
        + chunk(b"IEND", b"")
    )


class ActualBoundaryTests(unittest.TestCase):
    def test_png_sub_filter_recovers_exact_rgb(self):
        self.assertEqual(
            decode_rgb(png(zlib.compress(bytes((1, 20, 30, 40, 10, 10, 10)))), 2, 1),
            bytes((20, 30, 40, 30, 40, 50)),
        )

    def test_malformed_truncated_and_oversized_png_are_rejected(self):
        valid = png(zlib.compress(b"\x00abcdef"))
        wrong_crc = valid[:42] + bytes((valid[42] ^ 1,)) + valid[43:]
        for obj in (
            wrong_crc,
            valid[:-1],
            png(zlib.compress(bytes(4096))),
            png(b"not-deflate"),
            png(zlib.compress(b"\x08abcdef")),
        ):
            with self.subTest(length=len(obj)), self.assertRaises(ValueError):
                decode_rgb(obj, 2, 1)

    def test_previous_run_storage_is_aggregated_without_discarding_attempts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger = AttemptLedger(root / "ledger.sqlite3")
            for name, kept in (("prior", b"old"), ("current", b"fresh")):
                run = root / name
                run.mkdir()
                (run / "retained").mkdir()
                (run / "scratch").mkdir()
                (run / "retained" / "receipt").write_bytes(kept)
                (run / "scratch" / "log").write_bytes(b"trace")
                with ledger.lease() as owner:
                    ledger.register_root(owner, run)
                    ledger.reserve(owner, "convex-v00", False, "job")
            self.assertEqual(aggregate_bytes(ledger.run_roots(), "retained"), 8)
            self.assertEqual(aggregate_bytes(ledger.run_roots(), "scratch"), 10)
            self.assertEqual(ledger.counts()["attempted"], 2)

    def test_durable_budget_counts_failed_attempts_across_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.sqlite3"
            ledger = AttemptLedger(path)
            with ledger.lease() as first:
                _, nonce = ledger.reserve(first, "convex-v00", False, "test-job")
                ledger.transition(nonce, failure="test worker failed")
                with self.assertRaisesRegex(ResearchError, "already_active"), ledger.lease():
                    self.fail("lease unexpectedly acquired")
            ledger = AttemptLedger(path)
            with ledger.lease() as second:
                for expected in range(2, 33):
                    number, _ = ledger.reserve(second, "retry-v00", False, "test-job")
                    self.assertEqual(number, expected)
                with self.assertRaisesRegex(ResearchError, "cumulative_attempt_budget"):
                    ledger.reserve(second, "retry-v00", False, "test-job")
            self.assertEqual(
                ledger.counts(),
                {
                    "attempted": 32,
                    "rendered": 0,
                    "verified": 0,
                    "held": 0,
                    "failed": 1,
                },
            )
