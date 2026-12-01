# 001_foundation.sql

Creates the scoped metadata tables and seed roles. SQLite strict typing, checks, uniqueness and composite foreign keys protect normal service writes. The database migrator applies this script first.

See the [backend runbook](../../backend/README.md) and [verification report](../../docs/00-project/stage-05/VERIFICATION.md). Execute the synthetic suites from the repository root with `uv run --locked python -m unittest discover -s tests -p "test_stage05_*.py" -v`.
