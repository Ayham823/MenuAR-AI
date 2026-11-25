# backend/app/main.py

## Purpose and implementation
create_app is a FastAPI application factory. POST /jobs accepts multipart PNG/JPEG up to 5 MiB and 16 million pixels, decodes with Pillow and saves a canonical RGB PNG under a server-generated UUID. GET job returns state; POST retry is bounded; GET model requires success. No upload filename controls storage. Home serves the development page.

## Inputs outputs and dependencies
See backend/README.md for routes and commands; backend/requirements.lock.txt
pins the isolated Python environment. Jobs and artifacts stay under MENUAR_DEMO_DIR.
Provider input is a canonical local PNG; output is model.glb and result.json.

## Verification
The local preview issues its existing scoped session on permanent level pages. The API history accepts a stable level key. Run measurements, masks and model inputs require ownership. Latest defaults to the archived, validated Level 2 recipe and selects automatic Level 3 only with a compatible installed checkpoint, a successful private TripoSR generation, and matching saved input, mask, and mesh digests. This status represents inference readiness.

`python -m unittest discover -s backend/tests -p 'test_*.py' -v`
and the source documentation check. Tests include explicit negative cases.
Tracking: P2 #129; G2-13/14 and G4-02/03/04 (partial prototype).

## Errors security and limitations
Local development app with owner authentication and review gates; no external storage,
PostgreSQL, quota enforcement or stale-running recovery. Bind to 127.0.0.1.
The multipart framework may spool a body before the application checks size;
a deployment needs request-body limits upstream. Image decoding is bounded but
synchronous. The worker records the provider for each completed job.
The viewer requires internet; downloading GLB works independently of the CDN.
Tests verify HTTP/file behavior and GLB structure, not visual browser rendering
or device AR. These limitations must be addressed before a public deployment.

## Ownership review update
Private upload/status/model/retry routes now require owner authentication. DishStore replaces the queue store; owned uploads may attach a dish atomically. Anonymous access to historical jobs has been removed. See auth.py/dishes.py for review and session routes.

The app factory also installs public menu, QR and dish viewer routes. Set `MENUAR_PUBLIC_ORIGIN` to advertise a deliberately configured external origin.

The health endpoint reports the local API mode independently of worker
settings. The private download uses the format-level name `model.glb`.
The shared upload function passes an optional measured plate diameter to the
same transaction that queues the dish job. Standalone job uploads keep their
existing behavior.
The optional `MENUAR_SHOWCASE_DIR` mounts only the generated gallery after
the application routes. In this mode the owner interface is at `/upload`
and private app storage is separate from the static directory.
With `MENUAR_LOCAL_PREVIEW=1`, the upload form starts a dedicated owner
session for a request to the IPv4 loopback origin from a loopback client.
Cross-site bootstrap, non-loopback clients and other hostnames are rejected.
Leave this mode off for the restaurant app and LAN deployments.
The owner-only job history exposes image, GLB and USDZ availability for each
upload. Image delivery prefers the validated original bytes and falls back
to the saved input PNG for older uploads.
Upload normalization applies the EXIF orientation before writing the RGB
working PNG. Original bytes remain in the private job folder.

Private segmentation pilot assets are scoped to their source job and owner. The artifact route accepts the recorded mask, comparison, GLB and USDZ filenames.

Each private pilot is keyed by its reviewed variant. Uploads to Level 3 require a configured segmentation checkpoint.

The upload API validates the polygon on the oriented photo before creating the job and exposes its method in the owner history.

Completed mesh-density comparisons expose four owner-scoped artifacts under the source job. Incomplete comparisons stay out of history.
