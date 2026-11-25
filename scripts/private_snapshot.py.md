# Preserve and restore local MenuAR runs and model versions

The Ubuntu/WSL command snapshots one private job store with its SQLite database, inputs, preprocessing, models, job metadata, failed runs and any additional files in that store. Each `--resource LABEL DIRECTORY` adds one explicitly selected frozen directory, such as a historical model's weights and configuration or a research run with its checkpoints. Keep the labels and model versions in the experiment record. Use a new dated destination each time.

## Run from the project checkout in WSL

Finish uploads, queued jobs and model writes first. Use a private, native Linux filesystem and enough free space for the snapshot and a second copy during a restore drill. The output parent must already exist.

```bash
private_root="$HOME/.local/share/menuar-ai/private-backups"
install -d -m 700 "$private_root"
python3 scripts/private_snapshot.py backup \
  .local/phone-upload-preview-data "$private_root/rehearsal-v1" \
  --resource triposr-weights .local/phase11/weights \
  --resource baseline-burger .local/phase11/hamburger-run
python3 scripts/private_snapshot.py restore \
  "$private_root/rehearsal-v1" "$private_root/restored-rehearsal-v1"
```

The new restore directory contains `store/jobs.sqlite3`, run directories under `store/`, and `resources/<label>/` for each requested resource. Point an isolated local test configuration at the restored store when needed. The running application's storage and the original model directories are independent of the restore.

## Integrity and scope

The backup reads SQLite through its online backup API, checks database integrity, and compares its data version around the store copy. It copies committed WAL contents into one standalone database. It checks the store and frozen resource trees for changes, hashes file contents with SHA-256, verifies the staged copies, and records paths and hashes in a private versioned manifest. Restore verifies the manifest against the files copied and rereads the new copy. It requires a new destination and rejects links, special files, live jobs and overlapping sources. A temporary directory in the destination parent keeps partial outputs private until publication. Interrupted processes can leave a private staging directory for the operator to inspect.

The stored database includes private ownership and session records. Keep both the archive and restored copies outside Git, web roots and synchronized public directories. Files are stored with mode 0600 and directories with mode 0700. The design assumes trusted input directories and storage owned by the operator. SHA-256 detects corruption; anyone who can modify both payload and manifest can replace both. The snapshot uses filesystem permissions and stores the data unencrypted.

Select every model, run and private store you need explicitly. The package does not discover arbitrary checkpoints, capture installed software, or reproduce inference by itself. Preserve the matching code revision and environment with the model's release record. A local backup on the same disk supports rollback; recovery after losing the disk requires a suitably protected copy elsewhere.

## Verification

Run `python3 -m unittest discover -s tests/unit -p test_private_snapshot.py -v` on Linux. The test companion describes the automated regression cases.

On 2026-11-25 an isolated WSL restore matched all four SQLite tables from the phone store and recovered four completed jobs. SHA-256 comparisons against the original files covered 11 GLBs, 11 USDZs, 19 input or derived images, and five resource directories including the 1,677,246,742-byte TripoSR checkpoint and configuration, segmentation weights, two historical reconstruction runs, and nine decoder checkpoints. All restored files and directories passed the permissions check. The temporary restore was removed after comparison; the private archive was retained under the operator's WSL home. This drill measured data recovery. Inference replay and physical AR placement require their own tests.
