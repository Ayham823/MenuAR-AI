# Local mock upload pipeline

This is a local development prototype. It produces a fixed orange cube, not
food reconstruction. P2 can build application flows without waiting for the model.
FastAPI and multipart/testing APIs follow https://fastapi.tiangolo.com/tutorial/request-files/
and https://fastapi.tiangolo.com/tutorial/testing/. Viewer: https://modelviewer.dev/.

## Setup and run from repository root

```bash
python3 -m venv .venv-backend
.venv-backend/bin/python -m pip install -r backend/requirements.lock.txt
# Terminal 1
.venv-backend/bin/python -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8000
# Terminal 2, same repository working directory
.venv-backend/bin/python -m backend.app.worker
```

Open http://localhost:8000. Upload PNG/JPEG, wait for the worker, preview/download
the fixed mock GLB. Viewer script is pinned to model-viewer 4.4.0 and needs internet.
API documentation is at /docs. MENUAR_DEMO_DIR defaults to .local/menuar-demo;
set the same value for API and worker when overriding it. Local files and the
separate backend venv are ignored by Git.

## API contract

- POST /jobs: multipart field file; 202 returns UUID, queued status, attempts,
  provider=mock, error and model_url=null. Max source 5 MiB, PNG/JPEG only,
  MIME must match decoded format; max 16 million pixels. Stored RGB PNG strips metadata.
- GET /jobs/{uuid}: queued/running/succeeded/failed; model_url only on success.
- GET /jobs/{uuid}/model: GLB on success; 409 before success, 404 if unavailable.
- POST /jobs/{uuid}/retry: only failed jobs with fewer than 3 attempts; otherwise 409.
- GET /health: mode=mock. Unknown UUID 404; malformed UUID 422.

Worker executes outside HTTP and atomically claims one SQLite job. Failure records
generation_failed without internal paths. Retry is explicit; idle --once prints null.
Provider.generate(input_path, output_dir, config_path=None) returns schema_version=0.1, status,
relative model_path=model.glb, elapsed_seconds, provider and error; result.json
is written beside GLB. Replace MockProvider at the worker boundary when a real
model is validated. No training happens per upload.

## Checks

```bash
.venv-backend/bin/python -m unittest discover -s backend/tests -p 'test_*.py' -v
.venv/bin/python -m pytest -q
.venv/bin/python scripts/check_code_docs.py
```

The original test suite remains separate from backend dependencies. CI runs both
stdlib foundation tests and a backend job using the pinned backend environment.

## Current limits

Bind to localhost: no authentication, approval/publishing flow, PostgreSQL,
storage permissions, body-limit proxy or durable crash lease has been implemented.
A killed worker can leave a running job needing operator recovery. The upload
cap is checked after multipart parsing, so public deployment requires upstream
request size limits and quotas. No visual browser or AR device validation yet.
The fixture cube is structural test output; successful generation is not a
quality or research result. G4 production acceptance remains open.
