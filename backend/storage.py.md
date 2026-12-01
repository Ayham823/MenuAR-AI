# storage.py

Verifies input, stages and syncs bytes, atomically renames a private blob and validates reads. Recovery under the database write transaction quarantines recognized orphan files and reports unavailable live files.

See the [backend runbook](../backend/README.md) and [verification report](../docs/00-project/stage-05/VERIFICATION.md). Execute the synthetic suites from the repository root with `uv run --locked python -m unittest discover -s tests -p "test_stage05_*.py" -v`.
