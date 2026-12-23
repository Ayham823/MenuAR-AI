# app.py

Builds FastAPI, initializes the store and migrations during lifespan, validates bounded JSON, serves health and OpenAPI, and returns stable error codes with correlation IDs.

The launcher can enable versioned CPU generation. Only that POST route has a
larger bounded body allowance, and its Research origin and context are verified
before the middleware consumes the request body.

See the [backend runbook](../backend/README.md) and [verification report](../docs/00-project/stage-05/VERIFICATION.md). Execute the synthetic suites from the repository root with `uv run --locked python -m unittest discover -s tests -p "test_stage05_*.py" -v`.

Generation-enabled workspaces attach the Playground and close its phone session at shutdown.
