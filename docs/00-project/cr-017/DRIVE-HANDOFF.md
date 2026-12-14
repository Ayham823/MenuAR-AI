# GitHub and Drive handoff

Keep code, research documents and content identities in GitHub. Use a private Drive folder for
immutable approved packages. Share with named authorized accounts using Restricted access and
record custody, access, retention and the accepted source revision for every upload. Keep each new
release in its own subfolder and preserve prior versions. Confirm a download by readback before
recording an off-host copy. Keep the expected catalog SHA-256 in a separate trusted record.

## Authored recovery snapshot

Use the locked CPU profile from the checkout root. Use fresh paths within existing private
parents on each device. The example paths are portable across Windows and Ubuntu.

```sh
uv sync --locked
uv run --locked --no-sync python -m scripts.drive_handoff build .local/drive-delivery
uv run --locked --no-sync python -m scripts.drive_handoff verify .local/drive-delivery/DRIVE-CATALOG.json .local/drive-delivery/ARCHIVE_FILENAME --catalog-sha256 EXPECTED_CATALOG_SHA256
uv run --locked --no-sync python -m scripts.drive_handoff restore .local/drive-delivery/DRIVE-CATALOG.json .local/drive-delivery/ARCHIVE_FILENAME --catalog-sha256 EXPECTED_CATALOG_SHA256 --into .local/recovered-evidence
```

Create the local parent directory first. Substitute the exact ZIP filename and catalog hash from
the trusted delivery. Upload the ZIP and JSON as a pair. The catalog pins byte size, SHA-256,
the source Git commit and tree, and the canonical inner manifest. From a running
[loopback preview](DEVELOPMENT.md), open **Master Control Center → Backup & Recovery** to check
the outer pins and local free space. The local command validates ZIP inventory, file bytes,
SQLite integrity and migrations, and restores the committed artifacts. This check does not
contact Drive or rerun the original experiment. The fixture has no transferable login. To view
reviewed renders or point clouds, open their separately approved visual artifacts. Keep the
recovered database separate from any launcher-owned working store.

The snapshot supports only repository-authored recovery evidence and a bounded 64 MiB canonical
snapshot with at most 128 artifacts. Plan local space for both staging and the destination copy.
An interrupted build may retain an unlisted ZIP in the attempted output directory. Preserve
that evidence and retry in a new directory. A restore with a previously used destination fails.

Never place a live SQLite database, its journal, or its WAL or SHM files in a synchronized folder.
Each student uses their own checkout, credentials, local store and scratch. For authorized
peer-to-peer artifact transfers use the [existing exchange protocol](EXCHANGE.md). Real food,
externally licensed datasets, released weights, encrypted historical archives and other
non-fixture material require their own documented custody, rights, manifest and retention.
See [independent recovery and rights holds](RECOVERY.md). A fresh-root fixture test on one
computer does not satisfy the two-physical-device CR-017 acceptance requirement.
