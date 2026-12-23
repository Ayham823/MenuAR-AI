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
| `push [NAME]` | Sends every version the store lacks, then restores with an empty cache and checks every file |
| `update NAME` | Adds the newest version's missing files to this computer's folder. Stops if a file differs |
| `restore NAME [--version V] [--into NEW]` | Recreates a version under `<data>/versions/`. Older versions work once they were pushed |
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
- A shared collection lists its allowed file types. Other types, databases, model weights, links,
  names that start with a dot and names that suggest a secret are refused.
- The check reads names, not contents. Look at new files before you publish them.
- Withdrawing the scope stops `publish`, `push` and `merge`. It does not remove copies already sent.
- Nothing is overwritten or deleted. A restored folder with local edits is reported and kept.
- Publishing to the team store is not a licence, a public release or scientific approval.

## Two computers

1. Pull Git. `update NAME` brings the newest files into your folder. `restore` makes a separate copy.
2. Add your work to the folder, then `publish`, `push`, and commit the record.
3. The parent of a version is the version your folder really came from. If someone published in
   the meantime, or your folder never had the shared files, your version does not replace theirs:
   the collection has `diverged`, and further publishing waits for `merge`.
4. If Git shows a conflict in the record file, keep both entries.
5. `merge` stops and lists files that both sides changed. `--keep-both` saves both copies.
6. After a merge, run `update` before you publish again.

A copy on the Drive disk is uploaded only after the Drive app has synced it. `status` warns when
syncing is paused. A restore on another computer is the proof.

## Tests

`tests/test_data_versions.py` runs with a stand-in for DVC. `MENUAR_TEST_DVC=1` repeats the same
tests with real DVC; CI does this on Linux.
