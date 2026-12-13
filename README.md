# MenuAR AI

MenuAR AI is a greenfield research project for guided multi-view reconstruction of food, physical measurement and true-scale AR. The project aims to evaluate whether food-aware capture improves reconstruction under controlled evidence and capture budgets.

The [Master](docs/00-project/references/MenuAR_AI_Master.docx) governs scope and requirements. [WorkStages](docs/00-project/references/MenuAR_AI_WorkStages.docx) governs execution and verification. The [Stage 01 planning package](docs/00-project/stage-01/01.10-STAGE-01-VERIFICATION.md) is registered on main. [CR-001](https://github.com/Ayham823/MenuAR-AI/issues/146#issuecomment-7293896090) authorizes this Stage 02 foundation while formal Stage 01 acceptance and archive witness review remain pending.

## Start here — team coordination

Read [START_HERE](docs/handoff/START_HERE.md), [current status](PROJECT_STATUS.md), [next work](NEXT_WORK.md) and [mandatory agent rules](AGENTS.md) before any work. The stage references below and historical documents preserve their original scope; live progress and authorization are in the linked status and Issues. The current plan is Stage 14, subject to live verification.

## Development

Use x86-64 Windows or Linux/WSL with Python 3.12 and uv 0.13.0. The lockfile installs the CPU-only PyTorch wheel and the pinned quality tool. See the [environment setup](docs/00-project/stage-02/ENVIRONMENT.md) for bootstrap and the separate development, testing and future training profiles.

```text
uv sync --locked
uv run --locked --no-sync ruff check .
uv run --locked --no-sync ruff format --check .
uv run --locked --no-sync python -m unittest discover -s tests -v
```

Verification uses synthetic fixtures for the CPU environment, AI contracts, backend, training and browser workspaces. The [frontend runbook](frontend/README.md) covers the two active local platforms, Research & AI and Master Control Center, and all 15 Stage 07 and Stage 09 browser checks. Restaurant, public QR, and product account development remain deferred under CR-010.

## Project layout

| Directory | Ownership boundary |
| --- | --- |
| `ai/`, `capture/` | Versioned engine contracts, synthetic adapters, and guided capture planning |
| `backend/`, `frontend/` | Canonical development API, scoped storage, and the two local workspaces |
| `datasets/`, `training/`, `evaluation/` | Dataset and reference contracts, synthetic training/evaluation, and future research plans |
| `tests/`, `configs/`, `scripts/` | Verification, environment profiles and engineering utilities |
| `docs/` | Reference, project and evidence documentation in the [WorkStages structure](docs/README.md) |

Read the [contribution workflow](CONTRIBUTING.md) and [Stage 02 verification](docs/00-project/stage-02/VERIFICATION.md) before review. Earlier implementation remains historical material in the legacy checkout and Git history.

See the [CR-017 engineering runbook](docs/00-project/cr-017/DEVELOPMENT.md) for locked local verification and independent device setup.
