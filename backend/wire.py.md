# wire.py

Decodes seven allowlisted JSON envelopes into Stage 04 types, validates their Python invariants, emits canonical packets and publishes machine-readable JSON Schemas. Tests exercise capture, revision and evidence round trips.

See the [backend runbook](../backend/README.md) and [verification report](../docs/00-project/stage-05/VERIFICATION.md). Execute the synthetic suites from the repository root with `uv run --locked python -m unittest discover -s tests -p "test_stage05_*.py" -v`.
