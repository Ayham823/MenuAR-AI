# Host readings

Reads host memory, host CPU time and current process memory from Windows APIs or Linux `/proc`. Needs no extra package. Unsupported values are `None`. Used by [telemetry](telemetry.py.md) and [health](health.py.md); checked by `tests/test_observability.py`.
