# repository.py

Reads scope-qualified rows through parameterized queries and checks nested artifact IDs, digest pins and accessible bytes. The caller supplies an authenticated transaction and store.

See the [backend runbook](../backend/README.md) and [verification report](../docs/00-project/stage-05/VERIFICATION.md). Execute the synthetic suites from the repository root with `uv run --locked python -m unittest discover -s tests -p "test_stage05_*.py" -v`.
