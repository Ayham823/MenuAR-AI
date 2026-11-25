# backend/tests/test_demo.py

## Purpose and implementation
Integration tests use isolated temporary stores and FastAPI TestClient. A subprocess invokes the separate worker CLI. Cases cover upload-to-GLB, binary buffer/index consistency, persistence after reopen, concurrent claims, failures and retry cap, error privacy, malformed/oversized uploads, pixel limits, IDs and mock UI provenance.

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
Existing upload/queue tests now provision a test owner and send bearer credentials, including the reopened API client. Original integrity, concurrency and retry tests remain unchanged otherwise.

The health route reports the local API mode. Dashboard text identifies fixed
cube outputs, and job tests assert the active provider for the default worker.
The unified preview regression serves a static gallery and the existing
owner form at one origin. It exercises browser-session upload and processing,
and checks that SQLite remains outside the gallery.
The loopback preview test covers session creation, reuse of the existing
preview owner, and rejection of cross-site bootstrap, remote clients and
unexpected hostnames. Application writes still require the action header.
The upload history test verifies independent saved jobs, original image
bytes, the legacy image fallback and owner isolation.

Private pilot evidence is checked for both the source owner and a different owner.

The private history test covers mesh-density artifact discovery and denial for a different owner.
