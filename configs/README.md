# Environment profiles

| Profile | Execution and isolation |
| --- | --- |
| Development | `uv sync --locked` in the checkout. The dev group adds Ruff to the CPU environment. |
| Testing | Run CI in an isolated runner or set `UV_PROJECT_ENVIRONMENT=.venv-test` in a separate local shell before `uv sync --locked`. Retain the locked dev group because FastAPI's test client uses `httpx`. Run `uv run --locked --no-sync python -m unittest discover -s tests -v`. |
| Future training | Use a separate environment and approved dependency profile after device, data rights, model and resource decisions. Stage 02 defines no training package set. |

Use the same Windows/Linux CPU lock for all foundation checks. Keep each device's worktree, environment, and data root independent. See [setup](../docs/00-project/stage-02/ENVIRONMENT.md).

`engines` holds one file per engine version; see [engine versions](../backend/engine_catalog.py.md).

`drive-deliveries.json` holds the trusted size and SHA-256 pins for each approved private Drive delivery. Add a new entry for each new delivery and never edit an existing one. `python -m scripts.resume --drive-dir <folder>` checks a downloaded folder against these pins.
