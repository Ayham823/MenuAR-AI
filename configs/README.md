# Environment profiles

| Profile | Execution and isolation |
| --- | --- |
| Development | `uv sync --locked` in the checkout. The dev group adds Ruff to the CPU environment. |
| Testing | Run CI in an isolated runner or set `UV_PROJECT_ENVIRONMENT=.venv-test` in a separate local shell before `uv sync --locked --no-dev`. Run the standard-library suite with `uv run --locked --no-sync --no-dev python -m unittest discover -s tests -v`. |
| Future training | Use a separate environment and approved dependency profile after device, data rights, model and resource decisions. Stage 02 defines no training package set. |

Use the same Windows/Linux CPU lock for Stage 02. See [setup](../docs/00-project/stage-02/ENVIRONMENT.md).
