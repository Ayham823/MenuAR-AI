# Contributing to MenuAR AI

> **Continuous development within approved scope.** [Project Home #189](https://github.com/Ayham823/MenuAR-AI/issues/189) is the live authority for decisions and approvals; [NEXT_WORK](NEXT_WORK.md) holds the single execution queue. No data acquisition, weight use, real capture release, training, Locked Test, publication or stage transition without the applicable recorded release. Exact-head CI and owner approval precede merge.

Read [AGENTS.md](AGENTS.md), [current status](PROJECT_STATUS.md), [next work](NEXT_WORK.md) and the [team collaboration workflow](docs/handoff/COLLABORATION_WORKFLOW.md). Before each new or resumed task, synchronize GitHub, check other contributors' work and confirm a non-overlapping owner-assigned task and independent reviewer.

## Work and review

Create a focused branch from the current accepted `main`. Link the task or decision, describe the requirement, and include test evidence and known limitations in the PR. Record review against the exact head commit. Release and stage exit follow the governing acceptance criteria. A change that affects scope, evaluation or preservation follows the registered change-control process.

Keep earlier implementation, ignored artifacts and archives in their designated historical locations. Keep private data, credentials, checkpoints, generated results and backups out of Git. Link versioned manifests and controlled-access evidence where review requires them.

## Coding and verification

Pull requests run the complete Ubuntu checks, including the browser, Docker
and security scans. A push to `main` verifies the checked-out commit, locked
environment, lint and formatting. For a Windows change or release verification,
dispatch **MenuAR AI foundation and security** with **run_windows** selected
on the revision under review. A lightweight post-merge run is a different
check from the full pull-request or manually dispatched run.

- Use Python 3.12, UTF-8 and the repository's EditorConfig and Ruff configuration. Format with `uv run --locked ruff format .` and lint with `uv run --locked ruff check .`.
- Use descriptive names and type annotations for public contracts. Keep I/O, units and failure behavior explicit. Use synthetic fixtures for foundation checks.
- Run the [locked CPU checks](README.md#development) before review. When changing dependencies, update `pyproject.toml` and regenerate `uv.lock` with the pinned uv version. Record versions and results.
- Add an adjacent `<file>.md` for maintained source files that explains purpose, inputs and outputs, dependencies, execution and verification. Use WorkStages documentation areas to record cross-file decisions and evidence.
