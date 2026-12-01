# services.py

Coordinates authorized capture, artifact, reconstruction, registry, job, evidence and result writes. Mutations store the idempotency result with their SQL effects. Tests cover stale revisions, rollback and lineage.

See the [backend runbook](../backend/README.md) and [verification report](../docs/00-project/stage-05/VERIFICATION.md). Execute the synthetic suites from the repository root with `uv run --locked python -m unittest discover -s tests -p "test_stage05_*.py" -v`.
