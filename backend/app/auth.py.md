# backend/app/auth.py

## Purpose implementation inputs and outputs
install_auth returns the require_owner dependency, installs same-origin write checks and session/login/logout/me routes. HTTPBearer tokens authenticate API calls; browsers use a separate random HttpOnly SameSite=Strict cookie. Sessions expire server-side after eight hours. Cookie-authenticated mutations require X-MenuAR-Action: 1. Tokens and sessions are stored as SHA-256 of random 32-byte secrets, not human passwords.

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
The loopback upload preview uses a separate session cookie. The session
helper applies the same HttpOnly, SameSite and expiration settings to both
manual login and the preview session.
