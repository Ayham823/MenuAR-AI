# Migration 003

Stores immutable E02 snapshots beside reconstruction revisions and records historical evidence completeness. Older evidence starts incomplete and retains its original payload. New result inserts must match the exact preview geometry ID and SHA-256 recorded by the revision. The API rechecks older binds, review eligibility and referenced files when serving results and releases.

The [database guide](../../docs/02-architecture/stage-05/DATABASE.md) documents migration and recovery. The Stage 05 tests exercise rollback and recovery of an existing revision with missing spatial lineage.
