# errors.py

Defines a coarse HTTP status and stable public code for service faults. The app formats faults separately from protected internal diagnostics.

See the [backend runbook](../backend/README.md) and [verification report](../docs/00-project/stage-05/VERIFICATION.md). Execute the synthetic suites from the repository root with `uv run --locked python -m unittest discover -s tests -p "test_stage05_*.py" -v`.
