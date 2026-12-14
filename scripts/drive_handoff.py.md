# Portable recovery command

From the checkout root, run `uv run --locked --no-sync python -m scripts.drive_handoff --help`.
The workspace uses the canonical Stage 08 online SQLite backup, manifest and artifact inventory.
Only `build` runs an authored fixture. Verification and restoration read the archived results,
check every digest and migration, and leave existing destinations untouched. A restore produces
a separate engineering evidence store with no transferable workspace login. See
[Drive handoff](../docs/00-project/cr-017/DRIVE-HANDOFF.md) for exact commands and storage limits.
