# Local MenuAR prototype

This local development app uploads images, queues mock generation, associates
outputs with named dishes and requires owner approval before publication.
Published dishes appear on a public menu customers can open with a QR code.
The mock worker generates a fixed cube for this flow.

## Install and run

From repository root:

```bash
python3 -m venv .venv-backend
.venv-backend/bin/python -m pip install -r backend/requirements.lock.txt
# Provision a local account: copy its token from this one-time terminal output.
.venv-backend/bin/python -m backend.app.accounts create --name "Local owner"
# Terminal 1
.venv-backend/bin/python -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8010
# Terminal 2, same directory/environment
.venv-backend/bin/python -m backend.app.worker
```

Open http://localhost:8010, paste the token in the login field, create a named dish
with a PNG/JPEG and wait for review. Approve then publish; reject or unpublish
to remove public access. A replacement image resets review and publication.
Invalid first uploads leave a draft with a new-upload form. The viewer uses
model-viewer 4.4.0 from unpkg and requires internet; GLB download works separately.

Do not commit credentials. There is no public registration, guessed identity or
default key. Every CLI create issues a separate owner. Reuse your saved key for
login. Losing a key needs local reprovisioning; there is no password recovery.

```bash
.venv-backend/bin/python -m backend.app.accounts revoke --owner-id OWNER_UUID
```

MENUAR_DEMO_DIR defaults to .local/menuar-demo for API, CLI and worker. When
overriding it, set it identically in all terminals. Accounts and jobs persist in
the ignored SQLite directory. Stop the previous API/worker and restart both after
upgrading: an old worker cannot perform new dish state transitions.

## Authentication and request contract

API clients send Authorization: Bearer TOKEN (use Authorize in /docs).
POST /auth/session with JSON token creates a separate random HttpOnly,
SameSite=Strict browser cookie; its database record expires after eight hours.
HTTPS cookies are Secure; local HTTP is supported only for localhost development.
GET /auth/me returns id/name. POST /auth/logout deletes the current server-side
session. Cookie writes require X-MenuAR-Action: 1 and reject mismatched Origin.
Bearer keys remain valid until CLI revocation; logout revokes only the session.
Raw API/session tokens are never stored in SQLite; high-entropy values are hashed.
Source: https://docs.python.org/3/library/secrets.html and FastAPI security docs.

## Dishes and publication

| Route | Behavior |
|---|---|
| POST /dishes | JSON name (1–120), description (0–2000), returns owner draft |
| GET /dishes | Lists only current owner's dishes |
| GET /dishes/{id} | Owner metadata, job state, private preview and image links |
| POST /dishes/{id}/image | Multipart file; starts a new owned job and clears approval |
| GET /dishes/{id}/image | Canonical image, owner only |
| POST /dishes/{id}/approve | review → approved |
| POST /dishes/{id}/reject | review/approved/published → rejected |
| POST /dishes/{id}/publish | approved → published |
| POST /dishes/{id}/unpublish | published → approved |
| POST /dishes/{id}/reopen | rejected → review |
| GET /public/dishes/{id} | Anonymous narrow metadata only while published |
| GET /public/dishes/{id}/model | Anonymous GLB only while published and successful |

Worker success sets review; failure sets failed. A new image sets processing.
Every transition checks current job success and presence of the artifact.
An active queued/running job cannot be replaced. Failed retry returns processing.
Published metadata includes provider=mock and never discloses owner IDs/tokens.
## Public menu and QR

After publishing a dish, open the public menu from the owner dashboard. Expand
the sharing section to show the QR code. Open a dish to rotate it in the 3D
viewer, download the GLB or launch AR when the device supports it. Unpublish
the dish and refresh the menu to verify that both the listing and the customer
dish link reflect the change.

| Route | Behavior |
|---|---|
| GET /menu/{owner_id} | Public customer menu for an active owner |
| GET /public/menus/{owner_id} | Menu name and published dishes with available files |
| GET /menu/{owner_id}/qr.png | PNG QR code linking to the customer menu |
| GET /view/dishes/{dish_id} | Customer 3D and AR page for a published dish |

The menu and its QR remain available when all dishes have been unpublished.
All four routes work without a login. Menu metadata exposes the display name,
dish IDs, names and descriptions. Use a restaurant-facing display name when
creating the owner account.

Local QR codes point to the loopback address used to open the menu. For a
phone, configure `MENUAR_PUBLIC_ORIGIN` on the API with an origin reachable
from the device, such as `https://menu.example.com`. The origin contains only
the scheme, host and optional port. Serve the app at the root of that origin.
WebXR requires a secure context. Check each device's AR mode and the inline 3D
fallback separately using the [model-viewer AR guide](https://modelviewer.dev/examples/augmentedreality/).

## Jobs and uploads

POST /jobs still supports standalone owned uploads. GET /jobs/{id}, POST
/jobs/{id}/retry and GET /jobs/{id}/model now require the matching owner too.
Legacy jobs with no owner remain in storage without being assigned to anyone
and return 404 to authenticated owners. Anonymous private requests return 401;
other-owner and missing resources return 404; lifecycle conflicts return 409.

Image limits remain 5 MiB and 16 million decoded pixels, PNG/JPEG with matching
MIME, normalized to RGB PNG under a UUID. Never use client filenames for storage.
The worker is a separate process with atomic SQLite claims; retries are manual
and capped at three attempts. Provider.generate(input_path, output_dir,
config_path=None) produces model.glb and result.json. Replace MockProvider only
after validating a real model; it does not train per upload.

## Tests

```bash
.venv-backend/bin/python -m unittest discover -s backend/tests -p 'test_*.py' -v
.venv/bin/python -m pytest -q
.venv/bin/python scripts/check_code_docs.py
```

## Limits

Local prototype: no signup/recovery, rate limiting, deployment HTTPS setup,
PostgreSQL, distributed leases, storage quotas or audit trail. A killed worker
can leave a running job requiring operator recovery. Multipart parsing can spool
before application size checks; public deployments need upstream limits. Cookie
origin checking assumes a direct localhost service, not an unconfigured proxy.
Revocation/unpublication block new requests; they cannot recall completed
downloads or a file stream already authorized. Filesystem changes are not
transactional with SQLite, so failed/crashed operations may require cleanup.
Review/publication is owner approval, not independent academic review. All model
outputs remain mock. Browser rendering and AR devices are not verified by HTTP tests.
