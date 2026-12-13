import subprocess
import sys
import unittest
from pathlib import Path


class P03SpatialWorkerTests(unittest.TestCase):
    def test_calibrated_spatial_checks(self):
        # Native Torch allocations must stay outside the process running Stage 09's
        # independently bounded fixture worker and its memory regression checks.
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "unittest",
                "discover",
                "-s",
                "tests",
                "-p",
                "p03_spatial_checks.py",
                "-v",
            ],
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
