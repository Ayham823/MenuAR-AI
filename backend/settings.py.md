# settings.py

Reads the operator-selected data root and artifact byte limit. The database path and bounded request limit derive from those settings. Tests override the root with an isolated temporary directory.

See the [backend runbook](../backend/README.md) and [verification report](../docs/00-project/stage-05/VERIFICATION.md). Execute the synthetic suites from the repository root with `uv run --locked python -m unittest discover -s tests -p "test_stage05_*.py" -v`.
