# Stage 05 versioned API

Start the local application from the repository root. The [backend runbook](../../../backend/README.md) shows operator setup. `GET /openapi.json` describes commands and error responses. `GET /api/v1/contracts/{name}` provides JSON Schema for the eight supported packet types, including nested records.

## Endpoints

Public metadata routes are `GET /health/live`, `GET /health/ready`, `GET /openapi.json` and `GET /api/v1/contracts/{name}`. Scope routes below are relative to `/api/v1/scopes/{scope_id}`. Every scoped operation requires a bearer credential for that exact scope. An asterisk indicates routes restricted to private research or control audiences.

| Method and relative path | Behavior or packet name |
| --- | --- |
| POST `/artifacts` | Create immutable artifact metadata and bytes from kind, allowlisted media type, SHA-256 and base64. |
| GET `/artifacts/{artifact_id}` and `/artifacts/{artifact_id}/content` | Read metadata or verified attachment bytes. |
| POST `/sessions`, GET and PATCH `/sessions/{session_id}` | Create and read a capture session. PATCH closes intake after pending images are resolved. The response separates capture `status` from `processing_status`. |
| POST `/sessions/{session_id}/images` | Save `e01.input` with next sequence and original artifact. |
| GET and PATCH `/sessions/{session_id}/images/{image_id}` | Read the submitted image. PATCH applies a terminal `capture.assessment`. An accepted image requires the spatial gate. |
| POST `/sessions/{session_id}/revisions` * | Commit `update` (`e03.output`) and `spatial` (`e02.output`) together. The update identifies the exact predecessor and accepted image. |
| GET `/sessions/{session_id}/revisions/{revision}` * | Read a historical `reconstruction.state` and its spatial anchor when present. |
| POST `/models` and GET `/models/{model_id}` * | Register or read `model.registration`. |
| POST `/configurations` and GET `/configurations/{config_id}` * | Create or read an immutable `config.pin`. |
| POST `/jobs` and GET `/jobs/{job_id}` * | Record and read a job binding to a session, model and config. |
| POST `/jobs/{job_id}/attempts` and GET `/jobs/{job_id}/attempts/{attempt}` * | Append and read terminal attempt metadata. |
| POST `/sessions/{session_id}/evidence` and GET `/evidence/{evidence_id}` * | Write and read `capture.image_evidence` with registered lineage and record-level `completeness`. |
| POST `/results` * and GET `/results/{result_id}` | Save or read a staged preview result bound to the exact revision geometry ID and SHA-256. Returns current `evidence_status`. |
| POST `/releases` * and GET `/releases/{release_id}` | Create private release metadata when the result is evidence-complete. Reads report the current evidence status, including for historical candidates. |

A successful POST returns 201 and the committed metadata. PATCH and GET return 200. POST/PATCH require `Idempotency-Key` with up to 80 ASCII letters, numbers, periods, underscores or hyphens. Operation, scope, actor and key identify a request. Identical retries retain the committed ID and refresh session or result/evidence status where applicable. Release retries recheck the evidence gate. Reusing a key with changed data yields a conflict. A rejected transaction leaves the key available for a corrected request. The client supplies a UUID-hex image ID. The service generates the other resource IDs.

## Catalog

These routes list committed records only, so they need no credential.

| Method and path | Behavior |
| --- | --- |
| GET `/api/v1/catalog/engines` and `/engines/{id}` | Engine versions with commit, sources and command. |
| GET `/api/v1/catalog/levels` | Saved levels. Filter by `stage`, `engine`, `outcome` or `engine_version`. `limit` is at most 200. Pass `next` as `after` for the following page. |
| GET `/api/v1/catalog/levels/{id}` | One level with metrics, limitations and experiment record. |

## Capture and evidence status

Capture has `open` and `closed` states. A closed capture rejects new submissions and assessments. Authorized research or control processing can still add jobs, attempts, revisions and evidence. `processing_status` is `incomplete` while any accepted image lacks a revision or usable complete evidence, `awaiting_capture` when an open session has no such backlog, or `complete` after capture has closed and the backlog is resolved. Restaurant sessions use `capture_only`.

The paired revision request is `{"update": <e03.output packet>, "spatial": <e02.output packet>}`. E02 pins the same accepted assessment and original image, known intrinsics on the original grid, and a known camera pose into the revision frame. A successful evidence record carries that exact saved spatial observation. This draft accepts original-grid E02 anchors and direct preview geometry. Derived result assets and alternate image registration require validated lineage before a future endpoint can accept them.

For a result, `staged` means the preview geometry is available and its accepted images have no evidence receipts. `incomplete` means receipts leave coverage gaps or committed bytes are missing or corrupt. `evidence_complete` means all accepted images through the exact result revision have usable complete receipts. A complete receipt has persisted before/after states, the matching E02 snapshot, screening checks, preprocessing data or a documented inapplicable status, masks, a decision, and elapsed time and peak RAM. A preview-phase receipt also needs metric and quality reports. Collecting-phase reports, material, depth, angle and accelerator measurements can remain unavailable with reasons as applicable. Structural completeness permits private release metadata creation. Scientific verification, physical AR and public publication have separate review requirements.

Older revisions may lack their E02 anchor. Resubmit the exact stored before/after states and assessment with a valid E02 snapshot and a fresh key to attach that anchor once. Earlier evidence remains as originally recorded. If a gap needs a new receipt, append evidence from a distinct eligible job attempt. See [database recovery](DATABASE.md).

## Wire compatibility and errors

The version envelope carries a schema name, an exact `{"major":1,"minor":0}` version and an object payload. These transport schemas encode the existing Stage 04 Python data classes and record provenance. Tuples are arrays and enums are strings. Date/time fields are ISO date/time strings and capture timestamps require UTC. Integers use a signed SQLite-compatible range. Float fields accept finite JSON numbers. Strict intake rejects duplicate object keys, malformed UTF-8, nonfinite values, unknown fields, incorrect scalar or container types, oversized bodies and incompatible versions. Decoded records then pass the unchanged Stage 04 invariants. Persisted contracts are canonical JSON packets with version, and read routes expose the stored values. No other engine schemas are registered on this API.

Errors have the form `{"error":{"code":"invalid_contract","request_id":"..."}}`. Missing credentials yield 401, disallowed role or purpose yields 403, and unknown or foreign scoped resources yield 404. Conflicts, mismatched result geometry, missing spatial anchors and release requests with incomplete evidence yield 409. Unsupported content type yields 415, oversized intake yields 413, and malformed inputs or spatial mismatches yield 422. Unexpected server errors yield a generic 500. The readiness check reports 503 when dependencies are unavailable. `database_busy` is a 503 that can be retried. Client error bodies have no database details, internal stack trace, filesystem path or credential fields.
