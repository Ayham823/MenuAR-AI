# Manifest validation CLI

Purpose: validate the image manifest v0.1 without model dependencies. Input:
UTF-8 JSON plus a data root (default manifest directory). Output: JSON diagnostics
to stdout and exit 0/1/2 for success/violations/input failure. No files are changed.

`validate_manifest` checks required types, IDs, split/category consistency,
synthetic-fixture scope and paths. `asset_path` enforces a normalized relative
POSIX path and resolved root containment. `sha256` streams actual bytes and
detects changes or identical content crossing splits. `unique_keys` rejects
ambiguous duplicate JSON keys. `main` implements the CLI and error report.

Dependencies: Python standard library. Contract: docs/research/DATA_CONTRACT.md.
Related tests: tests/unit/test_check_manifest.py. Tracking: G2-04/05/06; P1 lead,
P2 reviewer. This is implementation progress, not a completed data audit.

```bash
python scripts/check_manifest.py data/examples/manifest_v0_1/manifest.json
python -m unittest discover -s tests/unit -p 'test_check_manifest.py' -v
```

Security: no network or asset execution, no output mutation; paths resolving
outside root fail. Errors cover schema/types, duplicate IDs, missing assets,
hash mismatch, split leakage and malformed input. Caller must use a trusted,
stable local data root: concurrent file changes are not transactionally locked.

Limitations: no image decoding, semantic similarity detection, license approval,
geometry/camera validation or mesh checksum verification. Multiple views of one
object within one split are valid. Additional fields are not validated.

Last verification: see PR validation results; no real Dataset or inference claim.
