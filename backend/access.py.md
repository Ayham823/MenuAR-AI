# access.py

Binds a hashed bearer token to a scope, identity, audience/purpose and role. The service passes the same SQLite transaction into the policy and resolves scope-qualified object access.

See the [backend runbook](../backend/README.md) and [verification report](../docs/00-project/stage-05/VERIFICATION.md). Execute the synthetic suites from the repository root with `uv run --locked python -m unittest discover -s tests -p "test_stage05_*.py" -v`.
