# Versioned private data (DEV-04)

`python -m scripts.data_versions` keeps a history of private data folders. DVC stores the bytes
by content, so a new version sends only changed files. SHA-256 decides whether a copy is right.

## Commands

    python -m scripts.data_versions status
    python -m scripts.data_versions remote "G:/My Drive/MenuAR-AI/dvc-store"
    python -m scripts.data_versions publish playground-trials
    python -m scripts.data_versions push
    python -m scripts.data_versions restore playground-trials

| Command | Effect |
| --- | --- |
| `status` | Compares this computer with the records and names folders without a decision |
| `remote FOLDER` | Chooses the store. The choice stays on this computer |
| `publish NAME` | Adds a version if any file changed |
| `push [NAME]` | Sends the newest versions, then restores them with an empty cache and checks every file |
| `restore NAME [--version V] [--into NEW]` | Recreates a version under `<data>/versions/`. Old versions work too |
| `merge NAME [--keep-both]` | Joins two versions made on different computers |

## Where things are

- **Git:** `configs/data-versions.json`. It holds the rights decision for each folder and one
  record per version: counts, size, a SHA-256 over all file digests, and the DVC address. Append
  only. File names stay private.
- **Computer:** `<data>/dvc` holds the DVC cache. `MANIFEST.json` in each version lists every
  file with its SHA-256.
- **Drive:** the store folder. Use Google Drive for desktop, so no key or cloud project is needed.

DVC addresses files with MD5. That is used only to find them. Integrity is decided by SHA-256.
DVC 3.67.1 runs through `uv tool run` with dependencies fixed to a date, outside `uv.lock`. The
first use needs the internet.

## Rules the tool enforces

- `local-only` folders cannot be published. Unclear rights mean `local-only`.
- Databases, model weights, links and files that look like secrets are refused.
- Nothing is overwritten or deleted. A restored folder with local edits is reported and kept.
- Publishing to the team store is not a licence, a public release or scientific approval.

## Two computers

1. Pull Git, then `restore` what you need.
2. Copy your work into the collection's folder, `publish`, `push`, and commit the record.
3. If both computers published from the same version, Git shows a conflict in the record file.
   Keep both entries. `status` then says `diverged`, and `publish` waits for `merge`.
4. `merge` stops and lists files that both sides changed. `--keep-both` saves both copies.

A copy on the Drive disk is uploaded only after the Drive app has synced it. `status` warns when
syncing is paused. A restore on another computer is the proof.

## Tests

`tests/test_data_versions.py` runs with a stand-in for DVC. `MENUAR_TEST_DVC=1` repeats the same
tests with real DVC; CI does this on Linux.
