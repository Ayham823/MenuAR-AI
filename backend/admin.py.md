# admin.py

Runs local initialization, trusted synthetic grant provisioning and storage reconciliation. Provisioning reads the token from an environment variable. The runbook lists operator commands.

See the [backend runbook](../backend/README.md) and [verification report](../docs/00-project/stage-05/VERIFICATION.md). Execute the synthetic suites from the repository root with `uv run --locked python -m unittest discover -s tests -p "test_stage05_*.py" -v`.
