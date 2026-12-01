import unittest

import torch


class CpuEnvironmentTests(unittest.TestCase):
    def test_imported_build_is_cpu_only(self):
        self.assertIsNone(torch.version.cuda)
        self.assertIsNone(torch.version.hip)
        self.assertFalse(torch.cuda.is_available())

    def test_tensor_arithmetic_and_autograd(self):
        values = torch.tensor([1.0, -2.0, 3.0], device="cpu", requires_grad=True)
        squared_total = values.square().sum()
        squared_total.backward()

        self.assertEqual(values.device.type, "cpu")
        self.assertEqual(squared_total.item(), 14.0)
        torch.testing.assert_close(values.grad, torch.tensor([2.0, -4.0, 6.0]))


if __name__ == "__main__":
    unittest.main()
