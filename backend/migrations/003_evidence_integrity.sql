ALTER TABLE evidence ADD COLUMN completeness TEXT NOT NULL DEFAULT 'incomplete'
    CHECK (completeness IN ('incomplete', 'complete'));

CREATE TABLE revision_spatial (
    scope_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision > 0),
    record_json TEXT NOT NULL CHECK (json_valid(record_json)),
    created_by TEXT NOT NULL REFERENCES identities(id),
    PRIMARY KEY (scope_id, session_id, revision),
    FOREIGN KEY (scope_id, session_id, revision)
        REFERENCES revisions(scope_id, session_id, revision)
) STRICT;

CREATE TRIGGER spatial_no_update BEFORE UPDATE ON revision_spatial
BEGIN SELECT RAISE(ABORT, 'spatial snapshot is immutable'); END;
CREATE TRIGGER spatial_no_delete BEFORE DELETE ON revision_spatial
BEGIN SELECT RAISE(ABORT, 'spatial snapshot is immutable'); END;

CREATE TRIGGER evidence_no_update BEFORE UPDATE ON evidence
BEGIN SELECT RAISE(ABORT, 'evidence is immutable'); END;
CREATE TRIGGER evidence_no_delete BEFORE DELETE ON evidence
BEGIN SELECT RAISE(ABORT, 'evidence is immutable'); END;

CREATE TRIGGER result_exact_geometry BEFORE INSERT ON results
WHEN NOT EXISTS (
    SELECT 1
    FROM revisions AS r
    JOIN artifacts AS a ON a.scope_id = r.scope_id AND a.id = r.geometry_id
    WHERE r.scope_id = NEW.scope_id AND r.session_id = NEW.session_id
        AND r.revision = NEW.revision AND r.geometry_id = NEW.artifact_id
        AND a.kind = 'reconstruction'
        AND json_extract(r.state_json, '$.payload.phase') = 'preview'
        AND json_extract(r.state_json, '$.payload.geometry.value.identifier') = a.id
        AND json_extract(r.state_json, '$.payload.geometry.value.sha256') = a.sha256
)
BEGIN SELECT RAISE(ABORT, 'result does not match the revision geometry'); END;

CREATE TRIGGER results_no_update BEFORE UPDATE ON results
BEGIN SELECT RAISE(ABORT, 'result is immutable'); END;
