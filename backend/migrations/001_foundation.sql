CREATE TABLE identities (
    id TEXT PRIMARY KEY,
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
) STRICT;
CREATE TABLE roles (name TEXT PRIMARY KEY) STRICT;
INSERT INTO roles VALUES ('reader'), ('operator'), ('administrator'), ('custodian');
CREATE TABLE scopes (
    id TEXT PRIMARY KEY,
    audience TEXT NOT NULL,
    purpose TEXT NOT NULL,
    CHECK ((audience = 'research' AND purpose = 'development') OR
           (audience = 'restaurant' AND purpose = 'restaurant') OR
           (audience = 'control' AND purpose IN ('administration', 'locked_test')))
) STRICT;
CREATE TABLE grants (
    token_sha256 TEXT PRIMARY KEY CHECK (length(token_sha256) = 64),
    identity_id TEXT NOT NULL REFERENCES identities(id),
    scope_id TEXT NOT NULL REFERENCES scopes(id),
    role TEXT NOT NULL REFERENCES roles(name),
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
) STRICT;

CREATE TABLE artifacts (
    scope_id TEXT NOT NULL REFERENCES scopes(id),
    id TEXT NOT NULL UNIQUE,
    version INTEGER NOT NULL DEFAULT 1 CHECK (version = 1),
    kind TEXT NOT NULL CHECK (kind IN ('image', 'reconstruction', 'manifest', 'evidence')),
    media_type TEXT NOT NULL,
    sha256 TEXT NOT NULL CHECK (length(sha256) = 64),
    size_bytes INTEGER NOT NULL CHECK (size_bytes > 0),
    created_by TEXT NOT NULL REFERENCES identities(id),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (scope_id, id)
) STRICT;
CREATE TABLE sessions (
    scope_id TEXT NOT NULL REFERENCES scopes(id),
    id TEXT NOT NULL,
    label TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
    created_by TEXT NOT NULL REFERENCES identities(id),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (scope_id, id)
) STRICT;
CREATE TABLE images (
    scope_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    id TEXT NOT NULL,
    sequence INTEGER NOT NULL CHECK (sequence >= 1),
    original_id TEXT NOT NULL,
    event_json TEXT NOT NULL CHECK (json_valid(event_json)),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'accepted', 'rejected')),
    assessment_json TEXT CHECK (assessment_json IS NULL OR json_valid(assessment_json)),
    assessed_by TEXT REFERENCES identities(id),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK ((status = 'pending' AND assessment_json IS NULL AND assessed_by IS NULL) OR
           (status != 'pending' AND assessment_json IS NOT NULL AND assessed_by IS NOT NULL)),
    PRIMARY KEY (scope_id, session_id, id),
    UNIQUE (scope_id, session_id, sequence),
    FOREIGN KEY (scope_id, session_id) REFERENCES sessions(scope_id, id),
    FOREIGN KEY (scope_id, original_id) REFERENCES artifacts(scope_id, id)
) STRICT;
CREATE TABLE revisions (
    scope_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision >= 0),
    predecessor INTEGER,
    image_id TEXT,
    checkpoint_id TEXT,
    geometry_id TEXT,
    state_json TEXT NOT NULL CHECK (json_valid(state_json)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK ((revision = 0 AND predecessor IS NULL AND image_id IS NULL AND checkpoint_id IS NULL AND geometry_id IS NULL)
        OR (revision > 0 AND predecessor IS NOT NULL AND predecessor = revision - 1
            AND image_id IS NOT NULL AND checkpoint_id IS NOT NULL)),
    PRIMARY KEY (scope_id, session_id, revision),
    UNIQUE (scope_id, session_id, image_id),
    FOREIGN KEY (scope_id, session_id) REFERENCES sessions(scope_id, id),
    FOREIGN KEY (scope_id, session_id, image_id) REFERENCES images(scope_id, session_id, id),
    FOREIGN KEY (scope_id, session_id, predecessor) REFERENCES revisions(scope_id, session_id, revision),
    FOREIGN KEY (scope_id, checkpoint_id) REFERENCES artifacts(scope_id, id),
    FOREIGN KEY (scope_id, geometry_id) REFERENCES artifacts(scope_id, id)
) STRICT;

CREATE TABLE model_registrations (
    scope_id TEXT NOT NULL REFERENCES scopes(id),
    id TEXT NOT NULL,
    model_key TEXT NOT NULL,
    model_revision TEXT NOT NULL,
    implementation_id TEXT NOT NULL,
    record_json TEXT NOT NULL CHECK (json_valid(record_json)),
    PRIMARY KEY (scope_id, id),
    UNIQUE (scope_id, model_key, model_revision),
    FOREIGN KEY (scope_id, implementation_id) REFERENCES artifacts(scope_id, id)
) STRICT;
CREATE TABLE config_versions (
    scope_id TEXT NOT NULL REFERENCES scopes(id),
    id TEXT NOT NULL,
    profile_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision >= 1),
    manifest_id TEXT NOT NULL,
    record_json TEXT NOT NULL CHECK (json_valid(record_json)),
    PRIMARY KEY (scope_id, id),
    UNIQUE (scope_id, profile_id, revision),
    FOREIGN KEY (scope_id, manifest_id) REFERENCES artifacts(scope_id, id)
) STRICT;
CREATE TABLE jobs (
    scope_id TEXT NOT NULL,
    id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    model_id TEXT NOT NULL,
    config_id TEXT NOT NULL,
    created_by TEXT NOT NULL REFERENCES identities(id),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (scope_id, id),
    UNIQUE (scope_id, session_id, id),
    FOREIGN KEY (scope_id, session_id) REFERENCES sessions(scope_id, id),
    FOREIGN KEY (scope_id, model_id) REFERENCES model_registrations(scope_id, id),
    FOREIGN KEY (scope_id, config_id) REFERENCES config_versions(scope_id, id)
) STRICT;
CREATE TABLE job_attempts (
    scope_id TEXT NOT NULL,
    job_id TEXT NOT NULL,
    attempt INTEGER NOT NULL CHECK (attempt >= 1),
    status TEXT NOT NULL CHECK (status IN ('failed', 'succeeded')),
    created_by TEXT NOT NULL REFERENCES identities(id),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (scope_id, job_id, attempt),
    FOREIGN KEY (scope_id, job_id) REFERENCES jobs(scope_id, id)
) STRICT;
CREATE TABLE evidence (
    scope_id TEXT NOT NULL,
    id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    image_id TEXT NOT NULL,
    job_id TEXT NOT NULL,
    attempt INTEGER NOT NULL,
    before_revision INTEGER,
    after_revision INTEGER,
    record_json TEXT NOT NULL CHECK (json_valid(record_json)),
    created_by TEXT NOT NULL REFERENCES identities(id),
    PRIMARY KEY (scope_id, id),
    UNIQUE (scope_id, session_id, image_id, job_id, attempt),
    FOREIGN KEY (scope_id, session_id, image_id) REFERENCES images(scope_id, session_id, id),
    FOREIGN KEY (scope_id, session_id, job_id) REFERENCES jobs(scope_id, session_id, id),
    FOREIGN KEY (scope_id, job_id, attempt) REFERENCES job_attempts(scope_id, job_id, attempt),
    FOREIGN KEY (scope_id, session_id, before_revision) REFERENCES revisions(scope_id, session_id, revision),
    FOREIGN KEY (scope_id, session_id, after_revision) REFERENCES revisions(scope_id, session_id, revision)
) STRICT;
CREATE TABLE results (
    scope_id TEXT NOT NULL,
    id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision > 0),
    artifact_id TEXT NOT NULL,
    created_by TEXT NOT NULL REFERENCES identities(id),
    PRIMARY KEY (scope_id, id),
    UNIQUE (scope_id, session_id, revision, artifact_id),
    FOREIGN KEY (scope_id, session_id, revision) REFERENCES revisions(scope_id, session_id, revision),
    FOREIGN KEY (scope_id, artifact_id) REFERENCES artifacts(scope_id, id)
) STRICT;
CREATE TABLE releases (
    scope_id TEXT NOT NULL,
    id TEXT NOT NULL,
    result_id TEXT NOT NULL,
    label TEXT NOT NULL,
    created_by TEXT NOT NULL REFERENCES identities(id),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (scope_id, id),
    UNIQUE (scope_id, label),
    FOREIGN KEY (scope_id, result_id) REFERENCES results(scope_id, id)
) STRICT;
CREATE TABLE idempotency (
    scope_id TEXT NOT NULL REFERENCES scopes(id),
    identity_id TEXT NOT NULL REFERENCES identities(id),
    operation TEXT NOT NULL,
    key TEXT NOT NULL,
    fingerprint TEXT NOT NULL CHECK (length(fingerprint) = 64),
    response_json TEXT NOT NULL CHECK (json_valid(response_json)),
    PRIMARY KEY (scope_id, identity_id, operation, key)
) STRICT;
