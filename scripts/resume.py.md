# Resume report («أكمل العمل»)

`python -m scripts.resume` is the shared entry point for every agent and computer. It is
read-only unless `--restore-into` or `--checks` is given.

- **Inputs:** the local Git checkout (`git fetch origin` unless `--offline`), the GitHub REST API
  through `gh api` or `GITHUB_TOKEN`, the `## Execution queue` table in `NEXT_WORK.md`, and,
  with `--drive-dir`, a folder holding a downloaded Drive delivery.
- **Claims:** an open PR or remote branch whose title or last branch segment contains `Q<N>`
  claims queue item `Q<N>`. The next task is the first `Ready` row whose dependencies are
  `Done` and that is unclaimed.
- **Drive:** every file in `configs/drive-deliveries.json` must match its committed size and
  SHA-256 before `scripts.drive_handoff.verify` checks the archive. `--restore-into` restores
  into a new directory and never overwrites an existing one. The receipt reports whether the
  artifact count and database digest match the pins.
- **Checks:** `--checks` runs the locked Ruff lint, format check and unit tests.
- **Output:** text by default, `--json` for agents. Exit code 1 only when a requested check fails.
- **Verification:** `tests/test_resume.py` covers queue parsing, claims, next-task selection and
  pinned Drive verification against the authored Stage 08 fixture.
