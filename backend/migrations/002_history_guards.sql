CREATE TRIGGER image_terminal BEFORE UPDATE ON images
WHEN OLD.status != 'pending' OR NEW.status = 'pending'
  OR NEW.scope_id != OLD.scope_id OR NEW.session_id != OLD.session_id OR NEW.id != OLD.id
  OR NEW.sequence != OLD.sequence OR NEW.original_id != OLD.original_id
  OR NEW.event_json != OLD.event_json OR NEW.created_at != OLD.created_at
BEGIN SELECT RAISE(ABORT, 'capture event and terminal assessment are immutable'); END;

CREATE TRIGGER accepted_revision BEFORE INSERT ON revisions
WHEN NEW.revision > 0 AND NOT EXISTS (
    SELECT 1 FROM images WHERE scope_id = NEW.scope_id AND session_id = NEW.session_id
        AND id = NEW.image_id AND status = 'accepted'
)
BEGIN SELECT RAISE(ABORT, 'revision requires an accepted image'); END;

CREATE TRIGGER revisions_no_update BEFORE UPDATE ON revisions
BEGIN SELECT RAISE(ABORT, 'revision is immutable'); END;
CREATE TRIGGER revisions_no_delete BEFORE DELETE ON revisions
BEGIN SELECT RAISE(ABORT, 'revision is immutable'); END;
CREATE TRIGGER artifact_no_update BEFORE UPDATE ON artifacts
BEGIN SELECT RAISE(ABORT, 'artifact metadata is immutable'); END;
CREATE TRIGGER artifact_no_delete BEFORE DELETE ON artifacts
BEGIN SELECT RAISE(ABORT, 'artifact metadata is immutable'); END;

CREATE INDEX images_pending ON images(scope_id, session_id, status, sequence);
CREATE INDEX evidence_session ON evidence(scope_id, session_id, image_id);
CREATE INDEX grants_by_identity ON grants(identity_id);
