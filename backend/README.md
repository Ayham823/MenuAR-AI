# Local MenuAR prototype

## Open the gallery and upload from one local site

On the existing Ubuntu installation with the research and backend
environments configured, run this from the unified-upload branch:

```bash
bash scripts/start_upload_preview.sh
```

Open `http://127.0.0.1:8010/` on the computer and choose **Upload a dish
photo**. This loopback-only preview opens the upload form directly and starts
a private browser session automatically. Upload a PNG or JPEG and enter the
measured plate diameter if available. After the
TripoSR worker finishes, review the GLB and publish to see the customer view.
The preview is bound to the computer. Use the separately configured
LAN demo for phone tests of the saved results.

The optional [phone gateway](../scripts/phone_upload_gateway.py.md) pairs a
phone with a separate loopback preview over trusted local Wi-Fi. Keep its
job data separate from your regular desktop preview and use the short-lived
pairing URL directly on the phone.

The level detail pages list each owner's uploads for that level,
including earlier jobs after a dish image is replaced. Use the same
`MENUAR_DEMO_DIR` for desktop and phone previews to share one job history.
New uploads preserve the original bytes alongside the processed input. Older
uploads show the saved processed input when the original is unavailable.

**AI Levels** links to separate upload pages for **Level 1 —
TripoSR** and **Level 2 — Preprocessing**. Level 2 reuses the archived
512-pixel alpha crop and padding routine and the same pinned TripoSR
runner and weights. Enable its comparison checkbox to queue both levels
from one photo. Each job keeps its selected level, input and results.
The primary Generate with Latest AI action opens the verified preprocessing recipe or automatic segmentation when the configured checkpoint and a successful, digest-matched Level 3 generation are present. The selector measures generation readiness. The Home ranking waits for matched food and device evaluation.

This local development app uploads images, queues mock generation, associates
outputs with named dishes and requires owner approval before publication.
Published dishes appear on a public menu customers can open with a QR code.
The default mock worker generates a fixed cube. An opt-in worker runs pretrained TripoSR on CPU.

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
Published dish metadata includes the recorded provider.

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
config_path=None) produces model.glb and result.json. The worker runs either MockProvider or the opt-in TripoSRProvider.
Each successful job records the selected provider. Inference uses existing weights.

## Run with TripoSR on CPU

The API, account tools and owner workflow use the same commands as above.
Stop the default mock worker before starting the TripoSR worker on the same
database. Provider selection is per worker process. Run one worker against this
local demo database to keep provider choice predictable.

Prepare three local paths: an isolated research Python environment, the pinned
MenuAR research checkout and the upstream assets directory. The runner used in
this integration is at commit
[`13bf5d2`](https://github.com/Ayham823/MenuAR-AI/tree/13bf5d2f3c913c866a25279f2d2cc9e5cb27b90f).
The [CPU setup](https://github.com/Ayham823/MenuAR-AI/blob/13bf5d2f3c913c866a25279f2d2cc9e5cb27b90f/docs/research/PHASES_0_11.md#reproduce-the-cpu-model-checks)
lists dependency and asset download commands. Keep the checkpoint, upstream
source and generated outputs outside tracked files. The research runner checks
the upstream commit and weight/config hashes and runs offline.

For the existing WSL installation, run from the feature worktree:

```bash
MENUAR_ROOT="$HOME/MenuAR-AI"
"$MENUAR_ROOT/.venv-backend/bin/python" -m backend.app.worker --provider triposr \
  --triposr-python "$MENUAR_ROOT/.venv/bin/python" \
  --triposr-runtime "$MENUAR_ROOT/.local/phase15-research" \
  --triposr-assets "$MENUAR_ROOT/.local/phase11"
```

On a new machine substitute your own absolute paths. The assets directory has
`TripoSR/` and `weights/` containing `model.ckpt`, `config.yaml` and
`dino-config.json`. Use the same `MENUAR_DEMO_DIR` for the API, account CLI
and worker if preserving an existing local database.

Upload a photo with one centered dish and a plain background. The API converts
uploads to RGB, so composite transparent examples on a neutral background before
uploading. The worker does no foreground segmentation. It creates a vertex-colored
GLB and records the CPU checkpoint, source commit, input and output hashes and
timing in the job's local `result.json`. Approve and publish before testing the
customer viewer. The current CPU worker loads TripoSR for each job.

Models must pass a local GLB 2.0 check with a 16 MiB cap and embedded resources.
The worker defaults to a 300-second timeout for its inference subprocess. An
operator may set `--triposr-timeout` in seconds for slower hardware. Failed jobs
enter the existing retry flow and retain the attempted provider in their status.
Check the worker terminal for details.

## Generate an iPhone Quick Look package

The worker can export USDZ from each newly generated GLB. Install OpenUSD and
Trimesh in the separate research Python environment. If the packages already
live in a separate dependency directory, add that directory to the worker's
`PYTHONPATH`. Keep the API environment unchanged.

```bash
"$MENUAR_ROOT/.venv/bin/python" -m pip install usd-core==26.5 trimesh
```

Add `--quick-look-python "$MENUAR_ROOT/.venv/bin/python"` to the worker command.
You can also add the option to the mock worker to test the publication flow
with its fixed cube. Start with a new upload. Jobs from prior versions keep
their existing GLBs and will have no server-generated package until rerun.

Measure the physical plate edge to edge and enter its diameter in centimeters
in the owner upload form. API callers can pass an optional
`plate_diameter_cm` form field on `POST /dishes/{dish_id}/image`. Each upload has
its own measurement. The USDZ exporter matches that value to the longest
horizontal span of the mesh. Check that the reconstruction includes the whole
plate and verify apparent size on the iPhone. Uploads without a measurement
use the existing 24 cm demo width. The original GLB retains its geometry and
scale, so confirm Android scale separately.

After approval and publication, the customer page passes the job-specific
USDZ into the existing viewer for Quick Look. The package can only be fetched
for the currently published job. Unpublishing or replacing the input
invalidates the old URL. If export fails, the GLB stays available and the
worker records the failure in `result.json`.

For physical device testing, serve the app at an origin reachable from the
iPhone and configure `MENUAR_PUBLIC_ORIGIN` to match before generating the
menu QR. Use an HTTPS origin before entering owner credentials on a phone.
Upload and publish on the computer, scan the menu QR in Safari, open the dish,
then try the AR action and place the model. Record device, iOS version, job
ID, build and the placement result. Also verify inline 3D and GLB download.
The published URL and package can be checked automatically. Record native
placement only after testing it on the physical phone.
Use the [milestone evidence record](../docs/templates/AI_AR_EVIDENCE.md) for
each new AI output that changes the delivered AR model.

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
Review/publication records owner approval. This development run uses pretrained
TripoSR with vertex colors. Dataset-backed quality, physical phone AR and peer
review remain open.

When the pinned U²-Net checkpoint is installed, the private preview offers experimental Level 3 generation at `/ai/segmentation`. Upload a dish and optionally generate the Level 2 reference from the same photo. The segmentation level retains the working input, mask, model, and available Quick Look export. See [segmentation setup](../ai/food_segmentation_pilot.py.md).

On the Level 3 upload page, select an automatic foreground or a reviewed target. Trace the desired outline with at least three points for a reviewed target. Compare & AR accepts multiple results from the same or different levels. The worker keeps the outline with the private job for repeatable processing.
