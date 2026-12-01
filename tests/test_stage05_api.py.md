# test_stage05_api.py

Runs FastAPI against temporary SQLite and artifact roots. Uses programmatically generated PNGs and small synthetic content, with tests for wire, authorization, replay, provenance and recovery.

See the [backend runbook](../backend/README.md) and [verification report](../docs/00-project/stage-05/VERIFICATION.md). Execute the synthetic suites from the repository root with `uv run --locked python -m unittest discover -s tests -p "test_stage05_*.py" -v`.
