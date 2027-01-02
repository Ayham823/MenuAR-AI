"""What the phone measured during an experiment: its movement, instructions and interruptions.

Nothing is kept without the person's consent to this recording, which is apart from the consent to
store photos. Only the fields named here are kept, so no camera label, address or picture gets in.
"""

import json
import math
import re

from backend import product_log as log
from backend.product_server import check, uid

CODE = re.compile("[A-Za-z0-9_.:-]{1,80}")
MODES = (
    "MANUAL", "GUIDED_MANUAL", "GUIDED_AUTOMATIC", "CONTINUOUS_WALK", "RESEARCH_EXPERIMENTAL",
)  # fmt: skip
TRACKING = (
    "MARKER_BASED", "MARKERLESS", "RELATIVE_TRACKING", "NATIVE_AR", "MANUAL_FALLBACK",
    "TRACKING_UNAVAILABLE",
)  # fmt: skip
# The category of a place. One that a build computed afterwards never comes from a phone.
POSES = dict(measured="MEASURED_POSE", estimated="ESTIMATED_POSE", unknown=None)
NUMBERS = ("azimuth", "elevation", "distance", "trackingConfidence", "markers", "reprojectionError")
NAMES = ("coordinateFrame", "calibrationId", "reason")
MOST_RECORDS, MOST_BYTES, MOST_FACTS = 200, 8 * 1024**2, 40


def number(value):
    check(type(value) in (int, float) and math.isfinite(value) and abs(value) < 1e15)
    return value


def name(value):
    check(isinstance(value, str) and CODE.fullmatch(value))
    return value


def experiment(db, session, body):
    """Start, change or stop the recording. Every change is an entry of its own in the log."""
    check(type(body["consent"]) is bool)
    if not body["consent"]:
        if (session.get("experiment") or {}).get("consent"):
            session["experiment"]["consent"] = False
            log.append(db, session["id"], log.EXPERIMENT, consent=False)
        return session.get("experiment")
    check(session["status"] in ("active", "paused"), 409, "capture_not_active")
    check(body["mode"] in MODES and body["tracking"] in TRACKING)
    device = body.get("device", {})
    check(isinstance(device, dict) and len(device) <= MOST_FACTS)
    for key, value in device.items():
        name(key)
        if isinstance(value, str):
            check(len(value) <= 300)
        elif value is not None and type(value) is not bool:
            number(value)
    found = dict(
        id=(session.get("experiment") or {}).get("id") or uid(),
        consent=True,
        mode=body["mode"],
        tracking=body["tracking"],
        device=device,
    )
    session["experiment"] = found
    log.append(db, session["id"], log.EXPERIMENT, **found)
    return found


def cleaned(record):
    kind, kept = record["kind"], dict(kind=record["kind"], at=int(number(record["at"])))
    if kind == "pose":
        known = record["knowledge"]
        check(known in POSES)
        kept.update(knowledge=known, category=POSES[known])
        kept.update({k: number(record[k]) for k in NUMBERS if record.get(k) is not None})
        kept.update({k: name(record[k]) for k in NAMES if record.get(k) is not None})
        # A place that is not known has no numbers that look like one.
        placed = all(k in kept for k in ("azimuth", "elevation", "coordinateFrame"))
        check(placed if known != "unknown" else "reason" in kept and "azimuth" not in kept)
    else:
        check(kind in ("instruction", "camera"))
        kept["code"] = name(record["code"])
    return kept


def place(raw):
    """Where the phone was at an ordinary photo, as it said itself."""
    return cleaned(raw | dict(kind="pose", at=raw["timestamp"]))


def records(db, session, body):
    """Keep one batch from the phone as one entry of the log."""
    check((session.get("experiment") or {}).get("consent"), 409, "no_recording_consent")
    check(session["status"] in ("active", "paused"), 409, "capture_not_active")
    rows = body["records"]
    check(isinstance(rows, list) and 0 < len(rows) <= MOST_RECORDS)
    kept = [cleaned(row) for row in rows]
    used = db.execute(
        "SELECT COALESCE(SUM(length(body)),0) FROM product_log WHERE sid=? AND kind=?",
        (session["id"], log.TRACK),
    ).fetchone()[0]
    check(used + len(json.dumps(kept)) <= MOST_BYTES, 413, "recording_full")
    log.append(db, session["id"], log.TRACK, experimentId=session["experiment"]["id"], records=kept)
    return dict(kept=len(kept))
