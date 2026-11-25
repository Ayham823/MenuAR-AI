# backend/app/worker.py

## Purpose and implementation
process_one claims a persisted job, calls a replaceable Provider, checks the staged GLB and records success/failure. Exceptions are logged locally; API errors are generic. CLI supports --once or a polling loop outside HTTP. A crashed running job has no lease recovery yet; there is no automatic retry.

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
synchronous. The default provider emits fixed mock geometry.
The viewer requires internet; downloading GLB works independently of the CDN.
Tests verify HTTP/file behavior and GLB structure, not visual browser rendering
or device AR. These limitations must be addressed before a public deployment.

## Ownership review update
Worker now uses DishStore so job success enters review and failure enters failed for the linked dish in one transaction. Existing NULL-owner jobs retain their historical processing behavior but cannot be read through authenticated owner APIs.

## Provider selection and staged output

Use the default mock provider for UI development or select `--provider triposr`
with the separate research interpreter, runner checkout and model assets.
Generation takes place in a temporary path under the job. Both files are
promoted after the GLB check, before marking the database job successful.
A failed job has a generic API error and the attempted provider name. The
worker logs the detail and never substitutes mock output for failed inference.

`--quick-look-python` optionally runs the shared USDZ exporter in an isolated
Python environment with a 45-second timeout. It records the package digest or
the failure in `result.json`. The verified GLB still reaches review when the
export fails. A retry clears any USDZ left from a previous incomplete attempt.
The worker passes the current job's measured plate diameter to the USDZ
exporter and records it with a successful package. Jobs without a measurement
continue to use the exporter's demo width.
Each job retains its selected generation level in the result metadata. The
preprocessing level retains the exact derived input with the generated asset.

Segmentation jobs retain the binary mask and record its digest before publishing the generated model.

Reviewed jobs record the polygon and the union mask digest in result.json.

The explicit reviewed-target path records the selected target, polygon and applied mask digest. It also keeps automatic-mask.png and its hash when available. Earlier unlabelled outlines retain their additive plate semantics.
