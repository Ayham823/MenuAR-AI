"""Live research decisions on the server: each is checked, shown once it is valid and used once.

The contract and the rule for a stale decision belong to ``integration/e06`` and are used from
there. Nothing here makes, ranks or changes a target. Off unless MENUAR_E06=1.
"""

import json
import logging
import math
import os
import sys
import time
from hashlib import sha256
from pathlib import Path
from threading import Lock

from backend import product_log as log

BRIDGE = Path(__file__).resolve().parents[1] / "integration/e06"
FORMAT, MOST_BYTES = "menuar.e06-decision.v1", 64 * 1024
ARRIVED_DEG = 10.0  # the phone may ask for less, never for more
CLOCK_MS = 2000
REPORTED = ("ACTIVE", "REACHED", "TRACKING_LOST", "CANCELLED")
SCHEMA = """
CREATE TABLE IF NOT EXISTS product_execution(did TEXT PRIMARY KEY,sid TEXT,state TEXT,revision INTEGER,issued INTEGER,until INTEGER,body TEXT);
CREATE INDEX IF NOT EXISTS product_execution_sid ON product_execution(sid);
"""
LOCK, RULES = Lock(), {}
logger = logging.getLogger(__name__)


def check(*args):
    from backend.product_server import check as real  # the server imports the store, which needs us

    real(*args)


def enabled():
    return os.environ.get("MENUAR_E06") == "1"


def rules():
    """The E06 modules, or None when this installation has none. Capture goes on without them."""
    with LOCK:
        if not RULES:
            sys.path.insert(0, str(BRIDGE))
            try:
                import contract
                import execution
                import shadow

                RULES.update(contract=contract, execution=execution, pin=shadow.PIN)
            except ImportError:
                logger.exception("No research decisions: integration/e06 does not load")
                RULES["pin"] = None
            finally:
                sys.path.remove(str(BRIDGE))
        return RULES if RULES["pin"] else None


def clock():
    return int(time.time() * 1000)


def name_of(sid):
    """The contract never carries a capture id itself."""
    return sha256(sid.encode()).hexdigest()


def captures(db, session):
    """(revision, digest) of the accepted photos, as the contract defines them."""
    rows = db.execute(
        "SELECT digest FROM product_frames WHERE sid=? ORDER BY pos", (session["id"],)
    ).fetchall()
    revision = session.get("stateRevision", session["acceptedCount"])
    return revision, sha256("\n".join(row[0] for row in rows).encode()).hexdigest()


def moment(db, session, calibration):
    status = dict(active="CAPTURING", paused="CAPTURE_PAUSED").get(session["status"], "ENDED")
    revision, digest = captures(db, session)
    name = name_of(session["id"])
    return RULES["execution"].Now(name, revision, digest, status, RULES["pin"], calibration)


def event(db, sid, did, state, reason=None, **more):
    log.append(db, sid, log.EVENT, decisionId=did, state=state, reason=reason, **more)
    db.execute("UPDATE product_execution SET state=? WHERE did=? AND sid=?", (state, did, sid))


def current(db, sid):
    """(decision id, state, body) of the decision that is still open, or None."""
    return db.execute(
        "SELECT did,state,body FROM product_execution WHERE sid=? "
        "AND state IN ('ACTIVE','REACHED','TRACKING_LOST')",
        (sid,),
    ).fetchone()


def stale(db, session, decision, calibration, frame=None):
    return RULES["execution"].refusal(decision, moment(db, session, calibration), clock(), frame)


def settle(db, session):
    """End an open decision that the capture has left behind."""
    if not enabled() or not rules():
        return
    row = current(db, session["id"])
    if row:
        decision = RULES["contract"].Decision(**json.loads(row[2]))
        found = stale(db, session, decision, decision.calibrationId)
        if found:
            event(db, session["id"], row[0], *found)


def file_of(database, sid):
    return database.parent / "e06" / "decisions" / (name_of(sid) + ".json")


def written(database, sid):
    try:
        return file_of(database, sid).stat().st_mtime_ns
    except OSError:
        return None


def mark(db, database, sid):
    """Changes whenever the page has to hear about a decision. Time alone can end one."""
    if not enabled():
        return None
    row = db.execute(
        "SELECT did,state,until FROM product_execution WHERE sid=? ORDER BY rowid DESC LIMIT 1",
        (sid,),
    ).fetchone()
    return written(database, sid), row and (row[0], row[1], clock() >= row[2])


def receive(db, session, database):
    """Read the newest answer of research. True when it asked for the end of the capture."""
    if not enabled() or not rules():
        return False
    settle(db, session)
    sid = session["id"]
    try:
        with file_of(database, sid).open("rb") as source:
            raw = source.read(MOST_BYTES + 1)
    except OSError:
        return False
    try:
        if len(raw) > MOST_BYTES:
            raise ValueError("Too large")
        text = raw.decode("utf-8")
        found = json.loads(text)
        if found["format"] != FORMAT:
            raise ValueError("Unknown format")
        if found["decision"] is None:
            unavailable(db, sid, found["unavailable"])
            return False
        decision = RULES["contract"].Decision(**found["decision"])
        offers = found.get("capabilities")
        offers = offers and RULES["contract"].Capabilities(**offers)
    except (ValueError, TypeError, KeyError, RecursionError):
        did = "unreadable-" + sha256(raw).hexdigest()
        if not db.execute("SELECT 1 FROM product_execution WHERE did=?", (did,)).fetchone():
            keep(db, sid, did, "REJECTED", 0, 0, 0, "")
            event(db, sid, did, "REJECTED", "unreadable_decision")
        return False
    did = decision.decisionId
    seen = db.execute("SELECT 1 FROM product_execution WHERE did=?", (did,)).fetchone()
    if seen or decision.sessionId != name_of(sid):
        # An answer for another capture is not this one's history, so it only reaches the server log.
        if not seen:
            logger.warning("Ignored a research decision for another capture")
        return False
    newest = db.execute("SELECT MAX(issued) FROM product_execution WHERE sid=?", (sid,)).fetchone()[
        0
    ]
    refused = stale(db, session, decision, decision.calibrationId)
    if newest and decision.issuedAt < newest:
        refused = "REJECTED", "out_of_order"
    stop = decision.action == "STOP"
    if not refused and decision.issuedAt > clock() + CLOCK_MS:
        refused = "REJECTED", "issued_in_the_future"
    if not refused and offers and offers.researchVersion != decision.researchVersion:
        refused = "REJECTED", "other_research_version"
    if not refused and stop:
        from backend.product_engines import PRODUCT

        if not offers or not offers.stopping:
            refused = "REJECTED", "stopping_not_published"
        elif session["acceptedCount"] < PRODUCT[session["scenario"]]["minimumPhotos"]:
            refused = "REJECTED", "engine_needs_more_photos"
    before = None if refused else current(db, sid)
    if before:
        event(db, sid, before[0], "SUPERSEDED", "new_decision")
    keep(
        db, sid, did, "RECEIVED", decision.stateRevision, decision.issuedAt, decision.validUntil,
        decision.model_dump_json(),
    )  # fmt: skip
    log.append(db, sid, log.REFUSED if refused else log.DECISION, source=FORMAT, raw=text)
    event(db, sid, did, "RECEIVED")
    if refused:
        event(db, sid, did, *refused)
        return False
    # A valid answer about newer photos shows that research has seen the photo of the last one.
    for (used,) in db.execute(
        "SELECT did FROM product_execution WHERE sid=? AND state='EXECUTED' AND revision<?",
        (sid, decision.stateRevision),
    ).fetchall():
        event(db, sid, used, "ACKNOWLEDGED")
    event(db, sid, did, "VALIDATED")
    event(db, sid, did, "ACTIVE")
    if stop:
        event(db, sid, did, "REACHED")
        event(db, sid, did, "EXECUTED")
    return stop


def unavailable(db, sid, reason):
    """Log that research gave no decision, once for each reason in a row."""
    if not isinstance(reason, str) or not 0 < len(reason) <= 80:
        raise ValueError("No reason")
    last = db.execute(
        "SELECT body FROM product_log WHERE sid=? AND kind=? ORDER BY seq DESC LIMIT 1",
        (sid, log.EVENT),
    ).fetchone()
    new = dict(decisionId=None, state="PROVIDER_UNAVAILABLE", reason=reason)
    if last is None or json.loads(last[0]) != new:
        log.append(db, sid, log.EVENT, **new)


def keep(db, sid, did, state, revision, issued, until, body):
    db.execute(
        "INSERT INTO product_execution VALUES(?,?,?,?,?,?,?)",
        (did, sid, state, revision, issued, until, body),
    )


def shown(db, session, database):
    """What the page may follow now: one valid decision, or none and why."""
    if not enabled():
        return None
    row = current(db, session["id"])
    found = dict(state=None, decision=None, unavailable=None, calibration=None)
    if row:
        found.update(state=row[1], decision=json.loads(row[2]))
    try:
        file = json.loads(file_of(database, session["id"]).read_bytes()[:MOST_BYTES])
        if file["format"] == FORMAT:
            lens = file.get("calibration")
            if lens:
                found["calibration"] = RULES["contract"].Calibration(**lens).model_dump()
            if not row and file["decision"] is None:
                found["unavailable"] = file["unavailable"]
    except (KeyError, OSError, TypeError, ValueError, RecursionError):
        pass
    return found


def deviation(decision, pose):
    """How far the camera was from the target that was asked for."""
    target = decision.targetPose
    a, b = math.radians(target.elevation), math.radians(pose.elevation)
    turn = (pose.azimuth - target.azimuth + 180) % 360 - 180
    cosine = math.sin(a) * math.sin(b) + math.cos(a) * math.cos(b) * math.cos(math.radians(turn))
    return dict(
        directionDeg=round(math.degrees(math.acos(min(1.0, max(-1.0, cosine)))), 2),
        azimuthDeg=round(turn, 2),
        elevationDeg=round(pose.elevation - target.elevation, 2),
        distance=None if target.distance is None else round(pose.distance - target.distance, 2),
    )


def arrival(db, session, decision, raw):
    """(pose, deviation, refusal) for a claimed arrival. A place that is not known never counts."""
    pose = RULES["contract"].CameraPose(**raw)
    if pose.knowledge not in ("measured", "estimated"):
        return pose, None, ("TRACKING_LOST", "no_position")
    found = stale(db, session, decision, pose.calibrationId, pose.coordinateFrame)
    if found:
        return pose, None, found
    if not decision.issuedAt - CLOCK_MS <= pose.timestamp <= clock() + CLOCK_MS:
        return pose, None, (None, "position_from_another_time")
    off = deviation(decision, pose)
    return pose, off, (None, "not_arrived") if off["directionDeg"] > ARRIVED_DEG else None


def report(db, session, body):
    """One event from the phone. ``accepted`` is false when it came too late or does not fit."""
    check(enabled() and rules(), 409, "research_off")
    sid, did, state = session["id"], body["decisionId"], body["event"]
    check(isinstance(did, str) and state in REPORTED)
    settle(db, session)
    row = db.execute(
        "SELECT state,body FROM product_execution WHERE did=? AND sid=?", (did, sid)
    ).fetchone()
    check(row, 404, "unknown_decision")
    if row[0] == state:
        return dict(decisionId=did, accepted=True, state=state, reason=None)
    refused = more = None
    if state not in RULES["contract"].NEXT.get(row[0], ()):
        refused = "does_not_follow"
    elif state == "REACHED":
        decision = RULES["contract"].Decision(**json.loads(row[1]))
        pose, off, found = arrival(db, session, decision, body["pose"])
        if found:
            refused = found[1]
        else:
            more = dict(pose=pose.model_dump(mode="json"), deviation=off)
    if not refused:
        reason = dict(CANCELLED="person_refused").get(state)
        event(db, sid, did, state, reason, **(more or {}))
    now = state if not refused else row[0]
    return dict(decisionId=did, accepted=not refused, state=now, reason=refused)


def claim(db, session, did, raw):
    """Check the decision that a photo says it answers, before the photo changes anything."""
    if did is None:
        return None
    check(enabled() and rules(), 409, "research_off")
    row = db.execute(
        "SELECT state,body FROM product_execution WHERE did=? AND sid=?", (did, session["id"])
    ).fetchone()
    check(row, 404, "unknown_decision")
    check(row[0] not in ("EXECUTED", "ACKNOWLEDGED"), 409, "decision_already_used")
    check(row[0] == "REACHED", 409, "decision_not_reached")
    decision = RULES["contract"].Decision(**json.loads(row[1]))
    pose, off, found = arrival(db, session, decision, raw)
    check(not found, 409, found and found[1])
    return dict(decisionId=did, pose=pose.model_dump(mode="json"), deviation=off)
