# backend/app/store.py

## Purpose and implementation
Store persists jobs in SQLite. create/get manage metadata; claim uses BEGIN IMMEDIATE to prevent two workers claiming one row; finish only transitions running jobs; retry accepts failed jobs below three attempts. Connections close after operations. The database is local development infrastructure, not the planned PostgreSQL deployment.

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
