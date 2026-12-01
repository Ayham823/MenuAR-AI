# Synthetic store backup and restore

Uses the canonical SQLite publication lock and artifact store to snapshot an isolated development fixture. A versioned manifest pins the verified database and blobs. Restore validates the manifest before creating a separate destination.

See the [Stage 08 operations runbook](../docs/02-architecture/stage-08/OPERATIONS.md) for execution.
