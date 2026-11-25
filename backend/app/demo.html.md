# backend/app/demo.html

## Purpose and implementation
Local Arabic prototype UI uploads multipart data, polls persisted jobs up to 120 seconds and exposes a GLB preview/download on success. Uses pinned model-viewer 4.4.0 from unpkg. All job states and errors use textContent; no user strings are interpolated into HTML. The cube provenance is visible and repeated at completion.

## Inputs outputs and dependencies
See backend/README.md for routes and commands; backend/requirements.lock.txt
pins the isolated Python environment. Jobs and artifacts stay under MENUAR_DEMO_DIR.
Provider input is a canonical local PNG; output is model.glb and result.json.

## Verification
`python -m unittest discover -s backend/tests -p 'test_*.py' -v`
and the source documentation check. Tests include explicit negative cases.
Tracking: P2 #129; G2-13/14 and G4-02/03/04 (partial prototype).

## Errors security and limitations
Local development app with owner authentication and review gates; no external storage,
PostgreSQL, quota enforcement or stale-running recovery. Bind to 127.0.0.1.
The multipart framework may spool a body before the application checks size;
a deployment needs request-body limits upstream. Image decoding is bounded but
synchronous. GLB output is fixed mock geometry; no real model has been run.
The viewer requires internet; downloading GLB works independently of the CDN.
Tests verify HTTP/file behavior and GLB structure, not visual browser rendering
or device AR. These limitations must be addressed before a public deployment.

## Ownership review update
Replaces anonymous upload with owner login, named dish creation/listing, image/model previews and review actions. Session cookies are HttpOnly; the browser never stores the API key in localStorage, clears the input after login, and uses textContent for metadata. New images reset publication. Invalid first upload leaves an editable draft with a retry upload form.

Owner login now adds the public menu and QR link to the dashboard. Published dish cards open the corresponding public customer page.

The dashboard labels completed models from their recorded provider. Mock
outputs remain explicitly marked, while a TripoSR model is identified as a
reconstruction from the supplied image.
The create and replacement upload forms can record the physical plate
diameter in centimeters. The card displays the measurement attached to the
current upload. Quick Look export uses it as a target width when enabled.
The combined gallery preview exposes this interface at `/upload` on the
same origin. The form's return link leads to the gallery home page.
The loopback preview hides the owner login and starts with the photo upload.
It generates a draft name from the visible filename. The usual owner
interface still asks for credentials and explicit dish details.

The upload page links back to the selected level's saved runs. Level 3 supports automatic foreground and an optional traced plate, or a reviewed outline for food only, food and plate, or the complete meal. Selecting an explicit target enables tracing. The earlier comparison level receives the same source file without segmentation-only form fields.
