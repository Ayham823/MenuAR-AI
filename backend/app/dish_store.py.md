# backend/app/dish_store.py

## Purpose implementation inputs and outputs
DishStore extends Store with additive SQLite migration, credential hashes, server-expiring hashed sessions, local provisioning/revocation, per-owner dishes and transactional lifecycle changes. A new image cancels approval/publication; a failed/successful worker completion updates only the currently linked dish job. New jobs require ownership; legacy NULL-owner jobs remain inaccessible. Atomic creation rejects replacement while a job is queued/running.

## Dependencies and execution
Uses the pinned backend environment, DishStore SQLite database, canonical image
files and provider outputs. Read backend/README.md for API and CLI examples.
Run `python -m unittest discover -s backend/tests -p 'test_*.py' -v`.
Tests use temporary data and no production identity or real Dataset.

## Errors permissions and limitations
401 means invalid identity, 403 means a rejected browser write, 404 hides missing
or other-owner resources, 409 means a lifecycle conflict, 422 invalid input.
SQLite migration retains legacy jobs without guessing owners. No public signup,
password recovery, rate limiting, PostgreSQL or distributed worker leases exist.
This remains a localhost development app; HTTPS and deployment controls are needed
for external use. Revocation stops new requests, not already-downloaded copies.
File responses begun just before unpublishing cannot be retroactively recalled.
Token output is sensitive and excluded from version control.

## Tracking verification and review
P2 #129; G4-06/G4-11/G4-22 partial. Independently review transitions and ownership.
See PR and docs/evidence/DISH_REVIEW_VALIDATION.md for verification results.

`public_menu` reads one active owner and its published successful jobs, omits missing GLBs, and projects each public dish to only ID, name and description.
Jobs store an optional plate diameter in centimeters. The API and worker
share the nullable SQLite column. Older rows have no measurement after
migration. Retrying a job keeps its measurement, and a replacement is a new job.
The loopback preview reuses its dedicated owner across restarts. It resolves
or creates that owner inside a SQLite write transaction and fails if the data
directory has multiple active owners with the reserved preview name.
`list_jobs` queries the owner's history directly instead of reading only
each dish's current job.
The result includes a published dish ID only for the current, explicitly published generation. Older jobs retain private history and per-run QR access.
