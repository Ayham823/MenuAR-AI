import subprocess
import sys
import unittest
from textwrap import dedent


class CpuEnvironmentTests(unittest.TestCase):
    def run_torch(self, source: str) -> None:
        # A prior Torch import would raise the lifetime peak RSS of unrelated fixture checks.
        result = subprocess.run(
            [sys.executable, "-c", dedent(source)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_imported_build_is_cpu_only(self):
        self.run_torch("""
            import unittest
            import torch

            checks = unittest.TestCase()
            checks.assertIsNone(torch.version.cuda)
            checks.assertIsNone(torch.version.hip)
            checks.assertFalse(torch.cuda.is_available())
        """)

    def test_tensor_arithmetic_and_autograd(self):
        self.run_torch("""
            import unittest
            import torch

            values = torch.tensor([1.0, -2.0, 3.0], device="cpu", requires_grad=True)
            squared_total = values.square().sum()
            squared_total.backward()

            checks = unittest.TestCase()
            checks.assertEqual(values.device.type, "cpu")
            checks.assertEqual(squared_total.item(), 14.0)
            torch.testing.assert_close(values.grad, torch.tensor([2.0, -4.0, 6.0]))
        """)


if __name__ == "__main__":
    unittest.main()
