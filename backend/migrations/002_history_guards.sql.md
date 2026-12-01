# 002_history_guards.sql

Adds terminal image, accepted revision and immutable revision/artifact triggers and indexes. The migrator applies it to the matching version-one schema. Upgrade tests preserve existing data.

See the [backend runbook](../../backend/README.md) and [verification report](../../docs/00-project/stage-05/VERIFICATION.md). Execute the synthetic suites from the repository root with `uv run --locked python -m unittest discover -s tests -p "test_stage05_*.py" -v`.
