# Stage 05 versioned API

Start the local application from the repository root. The [backend runbook](../../../backend/README.md) shows operator setup. `GET /openapi.json` describes commands and error responses. `GET /api/v1/contracts/{name}` provides complete JSON Schema for the seven Stage 04 packet types, including nested records.

## Endpoints

Public metadata routes are `GET /health/live`, `GET /health/ready`, `GET /openapi.json` and `GET /api/v1/contracts/{name}`. Scope routes below are relative to `/api/v1/scopes/{scope_id}`. Every scoped operation requires a bearer credential for that exact scope. An asterisk indicates routes restricted to private research or control audiences.

| Method and relative path | Behavior or packet name |
| --- | --- |
| POST `/artifacts` | Create immutable artifact metadata and bytes from kind, allowlisted media type, SHA-256 and base64. |
| GET `/artifacts/{artifact_id}` and `/artifacts/{artifact_id}/content` | Read metadata or verified attachment bytes. |
| POST `/sessions`, GET and PATCH `/sessions/{session_id}` | Create and read capture session. PATCH closes it after pending images are resolved. |
| POST `/sessions/{session_id}/images` | Save `e01.input` with next sequence and original artifact. |
| GET and PATCH `/sessions/{session_id}/images/{image_id}` | Read the submitted image. PATCH applies a terminal `capture.assessment`. An accepted image requires the spatial gate. |
| POST `/sessions/{session_id}/revisions` * | Commit `e03.output` with its exact predecessor and accepted image. |
| GET `/sessions/{session_id}/revisions/{revision}` * | Read a historical `reconstruction.state`. |
| POST `/models` and GET `/models/{model_id}` * | Register or read `model.registration`. |
| POST `/configurations` and GET `/configurations/{config_id}` * | Create or read an immutable `config.pin`. |
| POST `/jobs` and GET `/jobs/{job_id}` * | Record and read a job binding to a session, model and config. |
| POST `/jobs/{job_id}/attempts` and GET `/jobs/{job_id}/attempts/{attempt}` * | Append and read terminal attempt metadata. |
| POST `/sessions/{session_id}/evidence` and GET `/evidence/{evidence_id}` * | Write and read `capture.image_evidence` with registered lineage. |
| POST `/results` * and GET `/results/{result_id}` | Save or read a scoped result pointing to a preview revision and reconstruction asset. |
| POST `/releases` * and GET `/releases/{release_id}` | Save or read private release metadata for an exact scoped result. |

A successful POST returns 201 and the created metadata. PATCH and GET return 200. POST/PATCH require `Idempotency-Key` with up to 80 ASCII letters, numbers, periods, underscores or hyphens. Operation, scope, actor and key identify a request. Identical retries return the committed response. Reusing a key with changed data yields a conflict. The service derives resource IDs from UUIDs, except the client provides a UUID-hex image ID in the versioned capture event.

## Wire compatibility and errors

The version envelope carries a schema name, an exact `{"major":1,"minor":0}` version and an object payload. These transport schemas encode the existing Stage 04 Python data classes and record provenance. Tuples are arrays and enums are strings. Date/time fields are ISO date/time strings and capture timestamps require UTC. Integers use a signed SQLite-compatible range. Float fields accept finite JSON numbers. Strict intake rejects duplicate object keys, malformed UTF-8, nonfinite values, unknown fields, incorrect scalar or container types, oversized bodies and incompatible versions. Decoded records then pass the unchanged Stage 04 invariants. Persisted contracts are canonical JSON packets with version, and read routes expose the stored values. No other engine schemas are registered on this API.

Errors have the form `{"error":{"code":"invalid_contract","request_id":"..."}}`. Missing credentials yield 401, disallowed role or purpose yields 403, and unknown or foreign scoped resources yield 404. Conflicting revisions, keys, constraints or unavailable committed artifact files yield 409. Unsupported content type yields 415, oversized intake yields 413, and malformed or incompatible inputs yield 422. Unexpected server errors yield a generic 500. The readiness check reports 503 when dependencies are unavailable. Client error bodies have no database details, internal stack trace, filesystem path or credential fields.
