# Development levels ledger (Q5)

`python -m scripts.levels` keeps every preserved development level viewable, reproducible and
comparable without a parallel database.

- **Ledger:** `evaluation/levels.json`, append-only. Each level records ID, stage, engines,
  evidence classification (`authored`, `real_reported`, `real_verified`,
  `external_replica` for public non-food replica data used only as a control, `inferred`,
  `unknown`), outcome (negative results are kept), full commit, sources, saved metrics with
  units, limitations and either a reproduction command or the reason it cannot be rerun here.
- **Register:** `register ENTRY.json` appends one new level after the last one. It checks the
  required fields, S01–S35 stage, E01–E08 engines, classification, saved metric values and
  that the commit exists, and leaves every earlier byte of the ledger unchanged. Register each
  new experiment or result in the PR that produces it.
- **View saved:** `list`, `show ID` and `compare A B` read the ledger only and never recompute.
  Comparison marks metrics that are missing on one side or use different units, and warns when
  the evidence classes differ.
- **Reproduce:** `reproduce ID` adds a detached worktree at the pinned commit inside a new
  directory (default `.local/levels/<ID>-<UTC>`), runs the recorded module, removes the
  worktree and writes `stdout.txt`, `stderr.txt` and `receipt.json` (commit, lock digest,
  Python, platform, command, exit code, output digest, per-metric match). When the pinned
  `uv.lock` equals the current one the current locked interpreter is reused; otherwise the
  worktree runs `uv run --locked`. `--current` uses the present checkout. An existing
  destination is refused. Exit 1 when any metric differs.
- **Workspaces:** the Research and Control "AI Evolution" pages render the same ledger and a
  visual comparison of two chosen levels (saved values, unit check, bars for non-negative
  numbers, warning when evidence classes differ).
- **Verification:** `tests/test_levels.py` validates the ledger, metric matching, comparison,
  pinned-worktree reproduction of the Stage 08 drill, metric mismatch and refusal to reuse a
  destination.
