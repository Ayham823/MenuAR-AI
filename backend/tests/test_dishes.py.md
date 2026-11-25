# backend/tests/test_dishes.py

## Purpose implementation inputs and outputs
Integration and migration tests use two independent owners and an anonymous TestClient. They cover unauthorized access to every resource/action, approval order, public access revocation, replacement invalidation, failure/retry, invalid upload preservation, unavailable GLB, hashed credentials, CSRF, expiry/logout/revocation, legacy NULL-owner migration, metadata validation and CLI provisioning.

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
Diameter coverage checks valid and invalid entries, confirms invalid
replacements preserve published content, and verifies that measurements
belong to individual jobs and are nullable for legacy jobs.

The Level 3 regression checks checkpoint availability and owner-scoped history for all three segmentation variants.

The outline regression covers wrong levels, invalid coordinates, empty area, persistence and owner history.
