"""The unchangeable log of a capture: states, photos and every live decision that was shown.

Each entry holds the hash of the one before it, so a changed, missing or added entry shows. The
database refuses changes. Entries go only together with their capture, when its owner deletes it.
"""

import json
from datetime import UTC, datetime
from hashlib import sha256

FORMAT = "menuar.capture-log.v1"
# Only a valid decision of a research release that offers stopping gives this. None does yet.
RESEARCH = "RESEARCH_COMPLETE"
# Operational ends, the product's own.
PAUSED, PAUSES = "CAPTURE_PAUSED", ("DEVICE_UNAVAILABLE", "PROVIDER_UNAVAILABLE")
FINISHED, CANCELLED, LIMIT = "USER_FINISHED", "USER_CANCELLED", "OPERATIONAL_LIMIT_REACHED"
# What an entry is. A later calculation is OFFLINE_REPLAY and never enters this log.
STATE, MEASUREMENT, DECISION = "STATE", "LIVE_MEASUREMENT", "LIVE_DECISION"
EXPERIMENT, TRACK, BUILD = "EXPERIMENT", "LIVE_TRACK", "RECONSTRUCTION"
CORRECTION, TRIAL_CHECK = "CAPTURE_CONTINUED", "EXPERIMENTAL_CHECK"
WITHDRAWN = "PHOTO_WITHDRAWN"  # kept and named in the log, but no longer part of the capture
REFUSED, EVENT = "REFUSED_DECISION", "DECISION_EVENT"  # never shown; what became of one
SCHEMA = """
CREATE TABLE IF NOT EXISTS product_log(sid TEXT,seq INTEGER,stamp TEXT,kind TEXT,body TEXT,sha256 TEXT,PRIMARY KEY(sid,seq));
CREATE TRIGGER IF NOT EXISTS product_log_fixed BEFORE UPDATE ON product_log
BEGIN SELECT RAISE(ABORT,'The capture log cannot be changed'); END;
CREATE TRIGGER IF NOT EXISTS product_log_kept BEFORE DELETE ON product_log
WHEN NOT EXISTS(SELECT 1 FROM product_cleanup WHERE kind='run' AND id=OLD.sid)
BEGIN SELECT RAISE(ABORT,'The capture log goes only with its capture'); END;
"""


def link(previous, sid, seq, stamp, kind, body):
    text = json.dumps([previous, sid, seq, stamp, kind, body], separators=(",", ":"))
    return sha256(text.encode()).hexdigest()


def append(db, sid, kind, **values):
    """Add one entry. The caller holds the write lock."""
    last = db.execute(
        "SELECT seq,sha256 FROM product_log WHERE sid=? ORDER BY seq DESC LIMIT 1", (sid,)
    ).fetchone()
    seq, previous = (last[0] + 1, last[1]) if last else (1, "")
    stamp = datetime.now(UTC).isoformat()
    body = json.dumps(values, sort_keys=True)
    digest = link(previous, sid, seq, stamp, kind, body)
    db.execute("INSERT INTO product_log VALUES(?,?,?,?,?,?)", (sid, seq, stamp, kind, body, digest))


def decision(db, sid, raw, shown):
    """Keep a live decision exactly as it arrived, once for each time it changed."""
    row = db.execute(
        "SELECT body FROM product_log WHERE sid=? AND kind='LIVE_DECISION' "
        "AND json_extract(body,'$.source')='advice' ORDER BY seq DESC LIMIT 1",
        (sid,),
    ).fetchone()
    if row is None or json.loads(row[0])["raw"] != raw:
        append(db, sid, DECISION, source="advice", raw=raw, **shown)


def entries(db, sid):
    keys = ("seq", "at", "kind", "body", "sha256")
    rows = db.execute(
        "SELECT seq,stamp,kind,body,sha256 FROM product_log WHERE sid=? ORDER BY seq", (sid,)
    )
    return [dict(zip(keys, row, strict=True)) for row in rows]


def broken(sid, log):
    """The position of the first entry that does not fit, or None."""
    previous = ""
    for position, item in enumerate(log, 1):
        expected = link(previous, sid, position, item["at"], item["kind"], item["body"])
        if item["seq"] != position or item["sha256"] != expected:
            return position
        previous = expected
    return None
