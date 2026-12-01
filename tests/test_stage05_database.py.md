# test_stage05_database.py

Exercises ordered and checksum-aware migrations, migration rollback, upgrading a populated version-one schema and cross-scope foreign-key rollback in temporary databases.

See the [backend runbook](../backend/README.md) and [verification report](../docs/00-project/stage-05/VERIFICATION.md). Execute the synthetic suites from the repository root with `uv run --locked python -m unittest discover -s tests -p "test_stage05_*.py" -v`.
