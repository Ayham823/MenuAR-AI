# Development levels ledger (Q5)

`python -m scripts.levels` keeps every preserved development level viewable, reproducible and
comparable without a parallel database.

- **Ledger:** `evaluation/levels.json` for the early levels and one file per new level in
  [`evaluation/levels`](../evaluation/levels/README.md), named by its number. Saved levels never change. Each level records ID, stage, engines,
  evidence classification (`authored`, `real_reported`, `real_verified`,
  `external_replica` for public non-food replica data used only as a control, `inferred`,
  `unknown`), outcome (negative results are kept), full commit, sources, saved metrics with
  units, limitations and either a reproduction command or the reason it cannot be rerun here.
- **Register:** see [Add a level](#add-a-level). Register each new experiment or result, failures
  included, in the PR that produces it.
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

## Add a level

1. `python -m scripts.levels next` prints the first number that no known branch uses. Run
   `git fetch` first.
2. From a finished Playground trial, `draft` fills in the commit, engine version, input and output
   digests, options, metrics, time and memory. Local folder paths are left out:

   ```powershell
   python -m scripts.levels draft TRIAL.json colmap-surface-v2 entry.json --name short-name --title "Title" --stage S14 --classification real_reported --outcome mixed --limitations "What it does not show" --compare L14-public-real-food-n5k-colmap-sparse
   ```

   For other experiments, write the same JSON by hand.
3. Check the entry, then `python -m scripts.levels register entry.json`. It refuses missing fields,
   unknown commits and a number that another branch already uses.
4. If the merge reports a conflict on the level file, another branch took the number first. Run
   `git fetch`, then register the entry again under the next free number. Do not rename a level that
   is already on main.

The optional `experiment` object may hold `engine_version`, `trial`, `inputs`, `source_sha256`,
`options`, `environment`, `artifacts`, `resources`, `compared_with` and `conclusion`.
