# backend/app/dishes.py

## Purpose implementation inputs and outputs
Pydantic DishInput validates trimmed name (1–120) and description (0–2000). Owner-only routes create/list/detail dishes, upload/preview images, and approve/reject/publish/unpublish/reopen. Public routes return a narrow metadata projection and GLB only for currently published successful assets owned by an active account. Wrong-owner and missing resources both return 404.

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

The owner dish response exposes provider provenance from the completed job.
Queued and running requests have no final provider provenance on the dish.

Public metadata includes `quick_look_url` when the current job has both model
files. GET and HEAD for the USDZ require that exact job to remain published.
Replacement and revocation therefore block the old package URL. Existing
published GLB-only jobs continue to work.
The dish image upload accepts a finite positive `plate_diameter_cm` as an
optional multipart field. The value is linked to that specific job and shown
in the owner's response. The public response continues to expose only
customer-facing fields.
The optional multipart generation level selects the pinned baseline or the
preprocessing variant and belongs to that upload job.

The image endpoint accepts segmentation for the experimental third level.

The optional plate_outline form field contains normalized vertices for a Level 3 upload.

The optional segmentation_target field defaults to auto. The reviewed values food_only, food_and_plate and complete_meal require a normalized single polygon or a list of disconnected regions in plate_outline. Other levels reject reviewed targets before queueing the job.
