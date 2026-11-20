# Manifest contract acceptance tests

Inputs: isolated temporary manifests and byte fixtures. Outputs: unittest results;
also discovered by pytest. Dependencies: stdlib and scripts.check_manifest.

Covers valid multi-view grouping, duplicate sample IDs, object and content leakage,
changed hashes, missing files, relative path and symlink escape rules, inconsistent
categories, invalid split/types/hash/schema, synthetic scope and CLI JSON/exit codes.
The bundled real PNG development fixture is also validated. Byte fixtures in
temporary tests intentionally do not imply image decoding is implemented.

```bash
python -m unittest discover -s tests/unit -p 'test_check_manifest.py' -v
```

Temporary files are cleaned automatically. Symlink-specific validation skips only
if symlink creation is unavailable. No project data or GPU is used. Tests do not
establish data rights, full derivative identity or geometric correctness.

Tracking: G2-04/05/06; last verification recorded in the associated PR.
