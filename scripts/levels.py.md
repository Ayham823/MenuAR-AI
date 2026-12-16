# Development levels ledger (Q5)

`python -m scripts.levels` keeps every preserved development level viewable, reproducible and
comparable without a parallel database.

- **Ledger:** `evaluation/levels.json`, append-only. Each level records ID, stage, engines,
  evidence classification (`authored`, `real_reported`, `real_verified`,
  `external_replica` for public non-food replica data used only as a control, `inferred`,
  `unknown`), outcome (negative results are kept), full commit, sources, saved metrics with
  units, limitations and either a reproduction command or the reason it cannot be rerun here.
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
- **Workspaces:** the Research and Control "AI Evolution" pages render the same ledger.
- **Verification:** `tests/test_levels.py` validates the ledger, metric matching, comparison,
  pinned-worktree reproduction of the Stage 08 drill, metric mismatch and refusal to reuse a
  destination.
