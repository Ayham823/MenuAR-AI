# Stage 02 CPU Environment

The baseline targets x86-64 Windows and Linux/WSL, with Python 3.12, uv 0.13.0, PyTorch 2.15.0+cpu and Ruff 0.15.0. `uv.lock` constrains package artifacts and hashes. PyTorch resolves only from its explicit CPU index. Python is constrained to the 3.12 series so native WSL and Linux runners can use a compatible patch release. CI reports the actual interpreter and PyTorch versions.

## Bootstrap and verify

Install Python 3.12 through the host's approved installer. In a dedicated tooling virtual environment, run:

```text
python -m pip install --only-binary=:all: uv==0.13.0
uv --version
```

With that uv on PATH, run from the project root:

```text
uv sync --locked
uv lock --check
uv run --locked --no-sync ruff check .
uv run --locked --no-sync ruff format --check .
uv run --locked --no-sync python -m unittest discover -s tests -v
```

When multiple Python releases are present, pass the Python 3.12 interpreter path with `uv sync --locked --python <path>`. Keep Windows and WSL project environments separate. For WSL access to a shared working tree, set `UV_PROJECT_ENVIRONMENT` to a separate native Linux directory before synchronization. The [profile table](../../../configs/README.md) documents CI, separate local tests and future training.

The workflow runs on Ubuntu and Windows with read-only repository access, pinned actions, a locked CPU environment, Ruff and synthetic unit tests. GPU or accelerator support is a separate feasibility question. Presence of an integrated GPU or a WSL device bridge alone does not establish CUDA availability. No AI models are acquired by these commands.

Sources for tooling are [PyTorch CPU installation](https://pytorch.org/get-started/locally/) and [uv PyTorch integration](https://docs.astral.sh/uv/guides/integration/pytorch/).
