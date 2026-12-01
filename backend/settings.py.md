# settings.py

Reads the operator-selected data root and artifact byte limit. The database path and bounded request limit derive from those settings. Tests override the root with an isolated temporary directory.

The local preview also accepts an exact loopback origin and two fixed server-side read grants. The browser workspace is disabled by default. [Workspace runbook](../frontend/README.md)

See the [backend runbook](../backend/README.md) and [verification report](../docs/00-project/stage-05/VERIFICATION.md). Execute the synthetic suites from the repository root with `uv run --locked python -m unittest discover -s tests -p "test_stage05_*.py" -v`.
