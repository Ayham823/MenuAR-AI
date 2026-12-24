# Status, doctor and sync (DEV-07, DEV-09)

    .\start.ps1 -Status
    .\start.ps1 -Doctor
    .\start.ps1 -Sync

On Linux use `python -m scripts.workspace status`, `doctor` or `sync`. Add `-Offline` to skip
GitHub, or `--json` on the Python command for machine output.

| Action | What it does |
| --- | --- |
| Status | Code state, running workspaces, restored deliveries, data versions |
| Doctor | Tools, database, disk, packages, old commits, data store. Each problem has a next step |
| Sync | Fetches GitHub, verifies or restores pinned deliveries, restores missing data versions |

The exit code is 1 only for a problem marked `FAIL`. A `NOTE` needs attention but blocks nothing.
A delivery or version whose files are all there but do not match its record is `FAIL`.
An unfinished download is a `NOTE`.

## What sync never does

- It moves only a clean `main` forward. Other branches and local edits are left alone.
- It restores into new folders. It never overwrites, merges or deletes.
- It does not publish. `scripts.data_versions publish` and `push` stay deliberate steps.
- It never reads or copies the live SQLite database.

If two computers changed the same collection, it says so and waits for
[`merge`](data_versions.py.md#two-computers).

Doctor and sync check the Windows installation, or the Linux checkout they run in. For the
containers, status shows whether the Docker workspace answers; the engines image has its own
[check](engines.py.md).
