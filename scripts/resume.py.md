# Resume report («أكمل العمل»)

`python -m scripts.resume` is the shared entry point for every agent and computer. It is
read-only unless `--restore-into` or `--checks` is given.

- **Inputs:** the local Git checkout (`git fetch origin` unless `--offline`), the GitHub REST API
  through `gh api` or `GITHUB_TOKEN`, the `## Execution queue` table in `NEXT_WORK.md`, and,
  with `--drive-dir`, a folder holding a downloaded Drive delivery.
- **Claims:** an open PR or remote branch whose title or last branch segment contains `Q<N>`
  claims queue item `Q<N>` unless that branch is already merged into `origin/main`. The next
  task is the first `Ready` or `In progress` row of the queue on `origin/main` whose
  dependencies are `Done` and that is unclaimed; an unclaimed `In progress` row is partial
  work to resume. `available` lists every such row in priority order.
- **Fail closed:** no task is selected (`blockers` lists why) if the fetch failed or was
  skipped, HEAD/origin/main/status is unknown, the tree is dirty, the checkout is behind
  `origin/main`, local `main` has unpushed commits, the GitHub API or #189 is unreadable, or
  main CI is not green.
- **Drive:** every file in `configs/drive-deliveries.json` must match its committed size and
  SHA-256 before `scripts.drive_handoff.verify` checks the archive. `--delivery VERSION`
  selects one delivery; `--restore-into` requires exactly one selected delivery and a new
  directory. A delivery is `ok` only when all pins, the archive verification and the expected
  artifact count and database digest match.
  Without `--delivery`, pins with no file in the folder are skipped (all are reported if none
  is present). A delivery with `"kind": "bundle"` is a split backup bundle: its pinned files
  (including ordered archive parts) must match, the joined parts must match the pinned archive
  size and SHA-256, and the tar must hold `expected_members`; `--restore-into` extracts it
  into a new directory with the `data` extraction filter.
- **Checks:** `--checks` runs the locked Ruff lint, format check and unit tests.
- **Output:** text by default, `--json` for agents. Exit code 1 when a requested Drive verification/restore or check fails.
- **Verification:** `tests/test_resume.py` covers queue parsing, claims, next-task selection,
  every fail-closed condition, exit status, delivery selection and pinned verify/restore,
  mismatch and non-overwrite on an authored fixture.
