# Stage 05 database and migrations

SQLite stores scoped metadata and committed references. Files live under the separate, ignored data root. Connections enable foreign keys and use full synchronous operation. A write runs under `BEGIN IMMEDIATE`, including authorization, preconditions, all SQL changes and the idempotency result. The service reads scoped rows within a transaction. This baseline uses SQLite's local journal behavior and one serialized writer.

## Entity relationships

```mermaid
erDiagram
    IDENTITIES ||--o{ GRANTS : receives
    ROLES ||--o{ GRANTS : assigns
    SCOPES ||--o{ GRANTS : constrains
    SCOPES ||--o{ SESSIONS : owns
    SCOPES ||--o{ ARTIFACTS : owns
    SCOPES ||--o{ MODEL_REGISTRATIONS : owns
    SCOPES ||--o{ CONFIG_VERSIONS : owns
    SCOPES ||--o{ IDEMPOTENCY : isolates
    IDENTITIES ||--o{ IDEMPOTENCY : retries
    IDENTITIES ||--o{ SESSIONS : creates
    SESSIONS ||--o{ IMAGES : receives
    ARTIFACTS ||--o{ IMAGES : stores
    SESSIONS ||--o{ REVISIONS : preserves
    IMAGES o|--o| REVISIONS : advances
    REVISIONS o|--o| REVISIONS : precedes
    REVISIONS ||--o| REVISION_SPATIAL : anchors
    ARTIFACTS o|--o{ REVISIONS : checkpoints
    ARTIFACTS ||--o{ MODEL_REGISTRATIONS : implements
    ARTIFACTS ||--o{ CONFIG_VERSIONS : describes
    MODEL_REGISTRATIONS ||--o{ JOBS : pins
    CONFIG_VERSIONS ||--o{ JOBS : pins
    SESSIONS ||--o{ JOBS : groups
    JOBS ||--o{ JOB_ATTEMPTS : records
    JOB_ATTEMPTS ||--o{ EVIDENCE : produces
    IMAGES ||--o{ EVIDENCE : traces
    REVISIONS o|--o{ EVIDENCE : references
    REVISIONS ||--o{ RESULTS : supports
    ARTIFACTS ||--o{ RESULTS : supplies
    RESULTS ||--o{ RELEASES : versions
```

| Tables | Stored invariants |
| --- | --- |
| `schema_migrations` | Applied version, normalized script SHA-256 and timestamp. |
| `identities`, `roles`, `scopes`, `grants` | Active identities and scope-bound credential hashes. A scope fixes audience and purpose. The access service enforces role compatibility and active status. |
| `sessions`, `images`, `revisions`, `revision_spatial` | Scope-qualified capture and ordered immutable revisions. A new revision and its E02 snapshot commit together. Later revisions compare the exact predecessor and follow accepted image order. Capture closure affects intake and processing status is derived separately. |
| `artifacts` | Stable UUID-hex ID, owner/scope, kind, media type, size, SHA-256 and metadata version. Immutable rows. |
| `model_registrations`, `config_versions` | Unique model key/revision and profile/revision. Configuration revisions are sequential. Job records pin exact rows. |
| `jobs`, `job_attempts` | Session, model and configuration scope foreign keys. Store ordered, terminal attempt metadata. Success prevents another attempt. |
| `evidence` | One immutable record per image and job attempt. Pins image, attempt and available before/after revisions. Success matches the stored E02 snapshot. Each retained receipt records whether it met the structural evidence contract. |
| `results`, `releases` | The result must reference the exact geometry ID and digest of its preview revision. Release creation and retries require usable evidence for every accepted image through that revision. Historical release metadata reports current eligibility. |
| `idempotency` | Scope, identity, operation and key identify the original request fingerprint and committed response. |

SQLite enforces composite foreign keys on scoped relationships, uniqueness, payload JSON structure, and core revision and artifact guards. The service validates the Stage 04 wire semantics and resolves and rehashes nested artifact refs under the same scope. Metadata embedded in JSON cannot drive a path lookup directly. The [SQL scripts](../../../backend/migrations) are the executable schema.

## Migration and recovery operations

| Migration | Effect |
| --- | --- |
| [001 foundation](../../../backend/migrations/001_foundation.sql) | Creates scoped entities, artifact metadata and idempotency, then seeds the four roles. |
| [002 history guards](../../../backend/migrations/002_history_guards.sql) | Adds immutable history triggers and lookup indexes. Applies to a matching version-one database without rewriting its rows. |
| [003 evidence integrity](../../../backend/migrations/003_evidence_integrity.sql) | Creates `revision_spatial`, preserves older evidence as incomplete and guards new results against geometry substitution. |

Initialize or upgrade an isolated synthetic database with `uv run --locked python -m backend.admin init`. Application startup uses the same migrator. The migrator verifies the known checksum prefix, runs pending statements transactionally and rejects tampered or unsupported history. Line endings normalize to LF for cross-platform digests.

Migration 003 preserves existing revision, result and release rows. An old revision can recover its missing E02 anchor through the paired revision command only when the persisted parent, state and accepted assessment match. Existing evidence stays incomplete until a new complete receipt is committed. The API rejects invalid historical result bindings and computes current evidence status for valid drafts and release rows. Missing-file recovery rechecks digests after restoration.

Before applying a future upgrade to existing data, quiesce writers and preserve a checked database plus artifact-root backup. Restore both into a new, separate root and run SQLite integrity/foreign-key checks and storage reconciliation before adopting the copy. These migrations are forward-only. Downgrade by restoring a verified compatible backup. This procedure concerns Stage 05 development storage and leaves the legacy archive process under its existing governance.
