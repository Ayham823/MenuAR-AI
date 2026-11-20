# backend/app/mock_provider.py

## Purpose and implementation
Provider protocol accepts input_path and output_dir. MockProvider generates a fixed orange cube GLB plus result.json, atomically replacing model.glb. It never reconstructs the image. Uses stdlib struct/json only. The GLB contains indexed triangle geometry, buffer/accessor bounds and an unlit material.

## Inputs outputs and dependencies
See backend/README.md for routes and commands; backend/requirements.lock.txt
pins the isolated Python environment. Jobs and artifacts stay under MENUAR_DEMO_DIR.
Provider input is a canonical local PNG; output is model.glb and result.json.

## Verification
`python -m unittest discover -s backend/tests -p 'test_*.py' -v`
and the source documentation check. Tests include explicit negative cases.
Tracking: P2 #129; G2-13/14 and G4-02/03/04 (partial prototype).

## Errors security and limitations
Local-only prototype; no authentication, publication approval, external storage,
PostgreSQL, quota enforcement or stale-running recovery. Bind to 127.0.0.1.
The multipart framework may spool a body before the application checks size;
a deployment needs request-body limits upstream. Image decoding is bounded but
synchronous. GLB output is fixed mock geometry; no real model has been run.
The viewer requires internet; downloading GLB works independently of the CDN.
Tests verify HTTP/file behavior and GLB structure, not visual browser rendering
or device AR. These limitations must be addressed before a public deployment.

Provider.generate accepts optional config_path=None for compatibility with the
shared P1/P2 seam. The mock ignores config contents. Real provider validation
will define a separate configuration contract.
