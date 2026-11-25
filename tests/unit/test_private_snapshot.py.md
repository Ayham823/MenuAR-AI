# Private snapshot regression tests

Run `python3 -m unittest discover -s tests/unit -p test_private_snapshot.py -v` from the project root in Ubuntu/WSL. These standard-library tests use temporary directories and a real SQLite database in WAL mode. They check file contents and POSIX permissions, empty directories, checkpoint bytes, failed and succeeded history, active and concurrent updates, unsafe links, non-overwrite behavior, manifest changes and corrupt media. The suite never reads the operator's live store or weights.

The companion runbook for `scripts/private_snapshot.py` describes how to repeat the rehearsal with real files and the limitations of a local backup.
