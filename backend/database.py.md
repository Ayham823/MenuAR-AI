# database.py

Opens SQLite with foreign keys and full synchronous operation, owns rollback and transactions, and applies checksum-pinned SQL migration files. Use the local admin init command to execute migrations.

See the [backend runbook](../backend/README.md) and [verification report](../docs/00-project/stage-05/VERIFICATION.md). Execute the synthetic suites from the repository root with `uv run --locked python -m unittest discover -s tests -p "test_stage05_*.py" -v`.
