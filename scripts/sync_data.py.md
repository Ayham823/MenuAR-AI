# One-step data sync between computers

`python -m scripts.sync_data` moves an approved Drive delivery onto any computer without Drive
API credentials and without losing track of where it went.

1. In Drive, download the delivery folder named in `configs/drive-deliveries.json` (Drive gives
   a zip such as `sync-2026-12-16-<time>-001.zip`), or download its files.
2. Run `uv run --locked python -m scripts.sync_data`. It searches `~/Downloads`, every
   `/mnt/c/Users/*/Downloads` (WSL) and `%USERPROFILE%\Downloads`, or the paths given with
   `--from` (folder or zip, repeatable). `--delivery VERSION` picks a pin; default is the newest.
3. Every pinned file must match its size and SHA-256; split bundles must also join to the
   pinned archive with the expected member count (same checks as `scripts.resume`). Only
   pinned file names are read from a zip, and only when their size matches the pin.
4. Verified files are kept in `<data>/inbox/<version>/`, the delivery is restored once into
   `<data>/restored/<version>/`, and `<data>/registry.json` (`menuar.local-data.v1`) records the
   restore and its folders of 3D packages. `scripts.launch_workspace` loads those packages
   when no models flag is given.

`<data>` is `MENUAR_DATA` or `.local/menuar-data` in the checkout (git-ignored). Nothing is
overwritten or deleted: an existing restore is only re-verified, and an incomplete earlier inbox
is renamed `<version>.partial-<time>`. `--status` lists each pin and whether it is on this
computer; `--json` gives machine output; exit code 1 when the delivery is not verified.
Tests: `tests/test_sync_data.py`.

## Local readback (DEV-03)

Run `python -m scripts.sync_data --verify-local --json` to compare every pinned
version with a fresh private restore from its inbox. Use `--delivery VERSION`
for a single version. This needs temporary disk space. It never updates the
registry. Regular sync also checks actual restored bytes before registration.
A changed, missing, extra or linked entry blocks registration and preserves the
previous record. Existing viewer paths may still refer to that old record.
Treat local path lists as private. See the [catalog](data_catalog.py.md).
