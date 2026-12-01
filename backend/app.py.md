# app.py

Builds FastAPI, initializes the store and migrations during lifespan, validates bounded JSON, serves health and OpenAPI, and returns stable error codes with correlation IDs.

See the [backend runbook](../backend/README.md) and [verification report](../docs/00-project/stage-05/VERIFICATION.md). Execute the synthetic suites from the repository root with `uv run --locked python -m unittest discover -s tests -p "test_stage05_*.py" -v`.
