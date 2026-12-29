"""Product-side intake, screening decisions, session events and reconstruction."""

import asyncio
import base64
import json
import sqlite3
import time
from contextlib import closing
from datetime import UTC, datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from threading import Lock

from fastapi import WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from PIL import Image, ImageOps, ImageStat

from ai.contracts.capture import (
    CaptureAssessment,
    CaptureDisposition,
    CaptureEvent,
    CaptureGate,
    ImageGrid,
)
from ai.contracts.core import ArtifactRef, Observation
from ai.contracts.decision import Action, ActionOption, DecisionInput, DecisionOutput
from backend.capture_decision import decide
from backend.product_server import API, check, find, now, save, token_hash, uid

LOCK = Lock()
ENGINES = ("outline-hull-v1", "colmap-surface-v2", "plate-orbit-v1")


def normalize(body):
    check(isinstance(body.get("image"), bytes))
    try:
        with Image.open(BytesIO(body["image"]), formats=["JPEG", "PNG", "WEBP"]) as raw:
            check(raw.width * raw.height <= 16000000, 413)
            image = ImageOps.exif_transpose(raw).convert("RGB")
            image.thumbnail((1600, 1600))
            image.info.clear()
            out = BytesIO()
            image.save(out, "JPEG", quality=92)
            return out.getvalue(), image
    except (OSError, Image.DecompressionBombError) as error:
        raise ValueError("Invalid image") from error


def screen(db, session, body):
    check(session["status"] == "active", 409)
    jpeg, image = normalize(body)
    sid = session["id"]
    digest = sha256(jpeg).hexdigest()
    rows = db.execute(
        "SELECT digest,length(jpeg) FROM product_frames WHERE sid=?", (sid,)
    ).fetchall()
    check(sum(r[1] for r in rows) + len(jpeg) <= 40 * 1024**2, 413)
    stat = ImageStat.Stat(image.convert("L"))
    code = None
    if not 20 <= stat.mean[0] <= 240:
        code = "improve_light"
    elif min(image.size) < 96 or stat.stddev[0] < 5:
        code = "tracking_lost"
    elif any(r[0] == digest for r in rows):
        code = "extra_view"
    accepted = not code
    iid = uid()
    ref = ArtifactRef(iid, digest)
    index = session["acceptedCount"] + session["rejectedCount"] + 1
    event = CaptureEvent(sid, iid, index, datetime.now(UTC), ref, ImageGrid(*image.size))
    assessment = CaptureAssessment(
        event,
        CaptureGate.SCREENING,
        CaptureDisposition.REJECTED if code else CaptureDisposition.ACCEPTED,
        code or "screened",
    )
    last = accepted and len(rows) + 1 == session["plannedCount"]

    def policy(request):
        action = Action.RETAKE if code else Action.STOP_INCOMPLETE if last else Action.CORRECT
        option = ActionOption(
            action,
            code or ("Await reconstruction" if last else "Change viewpoint"),
            Observation.unknown("No calibrated utility"),
            (ref,),
        )
        return DecisionOutput(
            request.capture,
            ArtifactRef("screening-v1", sha256(Path(__file__).read_bytes()).hexdigest()),
            option,
            (),
            (),
        )

    result = decide(DecisionInput(assessment, None, None, ()), policy)
    if accepted:
        db.execute("INSERT INTO product_frames VALUES(?,?,?,?)", (sid, len(rows), digest, jpeg))
        session["acceptedCount"] += 1
    else:
        session["rejectedCount"] += 1
    if last:
        session["status"] = "incomplete"
    session["updatedAt"] = now()
    photo = dict(
        id=iid, viewpointId=str(len(rows)), disposition=assessment.disposition.value, code=code
    )
    db.execute(
        "INSERT INTO product_events VALUES(?,?,?,?,?,?,?)",
        (
            sid,
            index,
            digest,
            result.policy.sha256,
            result.selected.action.value,
            json.dumps(photo),
            session["updatedAt"],
        ),
    )
    return session


def process(db, req, s, method, path, b, root):
    parts = path.split("/")
    key = parts[1] if len(parts) > 1 else None
    email = s["account"]["email"]
    if method == "DELETE" and len(parts) == 2 and parts[0] in ("dishes", "capture-sessions"):
        from backend.product_lifecycle import remove

        check(not LOCK.locked(), 409)
        remove(db, s, key, parts[0] == "dishes")
        req.state.purge = True
        return Response(status_code=204)
    if parts[0] == "dishes" and len(parts) >= 3 and parts[2] in ("images", "cover"):
        dish = find(s["dishes"], key)
        images = dish["images"]
        if method == "POST" and path == f"dishes/{key}/images":
            check(len(images) < 24, 409)
            jpeg, _ = normalize(b)
            iid = uid()
            check(isinstance(b["alt"], str) and len(b["alt"]) <= 500)
            db.execute("INSERT INTO product_images VALUES(?,?,?)", (iid, email, jpeg))
            item = dict(
                id=iid, url=API + "/images/" + iid, alt=b["alt"], source="restaurant_upload"
            )
            images.append(item)
            return item
        if method == "DELETE" and len(parts) == 4 and parts[2] == "images":
            images.remove(find(images, parts[3]))
            db.execute("DELETE FROM product_images WHERE id=? AND email=?", (parts[3], email))
            return Response(status_code=204)
        if method == "PUT" and path == f"dishes/{key}/cover":
            item = find(images, b["imageId"])
            images.remove(item)
            images.insert(0, item)
            return dish
    if method == "POST" and path == "capture-sessions":
        dish = find(s["dishes"], b["dishId"])
        stamp = now()
        level = b.get("engine", ENGINES[0])
        check(level in ENGINES)
        session = dict(
            id=uid(),
            dishId=dish["id"],
            status="active",
            scenario=level,
            plannedCount=24 if level == ENGINES[2] else 12,
            acceptedCount=0,
            rejectedCount=0,
            createdAt=stamp,
            updatedAt=stamp,
            jobId=None,
        )
        s["sessions"].insert(0, session)
        return session
    if method == "POST" and path == f"capture-sessions/{key}/frames":
        return screen(db, find(s["sessions"], key), b)
    if method == "PATCH" and path == f"capture-sessions/{key}":
        session = find(s["sessions"], key)
        check(
            session["status"] in ("active", "paused")
            and b["status"] in ("active", "paused", "cancelled", "incomplete"),
            409,
        )
        session.update(status=b["status"], updatedAt=now())
        return session
    if method == "POST" and path == f"jobs/{key}/cancel":
        job = find(s["jobs"], key)
        check(job["status"] in ("queued", "running"), 409)
        job.update(status="cancelled", finishedAt=now())
        return job
    if method == "POST" and (path == "jobs" or path == f"jobs/{key}/retry"):
        prior = find(s["jobs"], key) if key else None
        session = find(s["sessions"], prior["sessionId"] if prior else b["sessionId"])
        check(session["scenario"] in ENGINES and session["acceptedCount"] >= 4, 409)
        if session["scenario"] == "plate-orbit-v1":
            check(session["acceptedCount"] == 24, 409)
        if prior:
            check(prior["status"] in ("failed", "cancelled") and session["jobId"] == key, 409)
        else:
            check(not session["jobId"] and session["status"] == "incomplete", 409)
        job = dict(
            id=uid(),
            dishId=session["dishId"],
            sessionId=session["id"],
            attempt=prior["attempt"] + 1 if prior else 1,
            status="queued",
            stage="prepare",
            progress=0,
            error=None,
            modelId=None,
            createdAt=now(),
            finishedAt=None,
        )
        session["jobId"] = job["id"]
        s["jobs"].insert(0, job)
        req.state.work = (root, email, job["dishId"], session["id"], job["id"], session["scenario"])
        return job
    return None


def execute(root, email, dish, sid, jid, level):
    from backend.product_rebuild import finish, owner, prepare

    with LOCK, closing(sqlite3.connect(root / "product.sqlite")) as db:
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                s = owner(db, email, dish)
                job = find(s["jobs"], jid)
                if job["status"] != "queued":
                    return
                job.update(status="running", stage="align", progress=0.1)
                save(db, s)
            folder = root / "runs" / jid
            folder.mkdir(parents=True)
            frames = db.execute(
                "SELECT jpeg,digest FROM product_frames WHERE sid=? ORDER BY pos", (sid,)
            )
            data = []
            for jpeg, digest in frames:
                if sha256(jpeg).hexdigest() != digest:
                    raise ValueError("Changed frame")
                data.append(base64.b64encode(jpeg).decode())
            if len(data) != find(s["sessions"], sid)["acceptedCount"]:
                raise ValueError("Missing frame")
            images = prepare(data, folder)
            from backend.playground import cancelled

            def stopped():
                return find(owner(db, email, dish)["jobs"], jid)["status"] == "cancelled"

            token = cancelled.set(stopped)
            try:
                finish(db, root, email, dish, sid, jid, uid(), folder, level, images)
            finally:
                cancelled.reset(token)
        except Exception:
            import logging

            logging.getLogger(__name__).exception("Product job failed %s", jid)
            with db:
                db.execute("BEGIN IMMEDIATE")
                s = owner(db, email, dish)
                job = find(s["jobs"], jid)
                if job["status"] != "cancelled":
                    job.update(
                        status="failed",
                        finishedAt=now(),
                        error=dict(code="engine_unavailable", retryable=True),
                    )
                    save(db, s)


def snapshot(database, token, sid, previous, command):
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT data FROM owners JOIN sessions USING(email) WHERE token=? AND expires>?",
            (token, time.time()),
        ).fetchone()
        if not row:
            return False
        s = json.loads(row[0])
        session = next((x for x in s["sessions"] if x["id"] == sid), None)
        if not session or session["status"] == "cancelled":
            return False
        if command in ("pause", "resume") and session["status"] in ("active", "paused"):
            session["status"] = "paused" if command == "pause" else "active"
            save(db, s)
        n = session["acceptedCount"]
        count = n + session["rejectedCount"]
        marker = (count, session["status"])
        if previous == marker and not command:
            return None
        row = db.execute(
            "SELECT action,photo FROM product_events WHERE sid=? ORDER BY pos DESC LIMIT 1", (sid,)
        ).fetchone()
        photo = json.loads(row[1]) if row and previous and previous[0] != count else None
        action = row[0] if row else "correct"
        if session["status"] == "incomplete":
            action = "stop_incomplete"
        code = (
            "not_enough_views"
            if action == "stop_incomplete"
            else (photo or {}).get("code") or ("extra_view" if n else "hold_still")
        )
        seq = db.execute(
            "INSERT INTO product_sequence VALUES(?,1) ON CONFLICT(sid) DO UPDATE SET seq=seq+1 RETURNING seq",
            (sid,),
        ).fetchone()[0]
        return marker, dict(
            sessionId=sid,
            sequence=seq,
            action=action,
            code=code,
            photo=photo,
            pose=dict(value=None, knowledge="unknown"),
            target=None,
            viewpoints=[
                dict(
                    id=str(i),
                    azimuthDeg=i * 360 / session["plannedCount"],
                    elevationDeg=0,
                    state="accepted" if i < n else "missing",
                )
                for i in range(session["plannedCount"])
            ],
            distance="warn",
            height="warn",
            sharpness="warn",
            light="bad" if code == "improve_light" else "warn",
            countdown=None,
        )


def install(app, database):
    with closing(sqlite3.connect(database)) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS product_cleanup(kind TEXT,id TEXT,PRIMARY KEY(kind,id));
        CREATE TABLE IF NOT EXISTS product_frames(sid TEXT,pos INTEGER,digest TEXT,jpeg BLOB,PRIMARY KEY(sid,pos));
        CREATE TABLE IF NOT EXISTS product_events(sid TEXT,pos INTEGER,digest TEXT,policy TEXT,action TEXT,photo TEXT,stamp TEXT,PRIMARY KEY(sid,pos));
        CREATE TABLE IF NOT EXISTS product_images(id TEXT PRIMARY KEY,email TEXT,jpeg BLOB);
        CREATE TABLE IF NOT EXISTS product_sequence(sid TEXT PRIMARY KEY,seq INTEGER);
        """)

    @app.websocket(API + "/capture-sessions/{sid}/guidance")
    async def guidance(ws: WebSocket, sid: str):
        if (
            ws.headers.get("origin")
            != ("https://" if ws.url.scheme == "wss" else "http://") + ws.headers["host"]
        ):
            await ws.close(code=1008)
            return
        token = token_hash(ws.cookies.get("product_session", ""))
        marker = command = None
        try:
            while True:
                result = await asyncio.to_thread(snapshot, database, token, sid, marker, command)
                if result is False:
                    await ws.close(code=1008)
                    return
                if result:
                    if marker is None:
                        await ws.accept()
                    marker, event = result
                    await ws.send_json(event)
                command = None
                try:
                    msg = await asyncio.wait_for(ws.receive_json(), 0.25)
                    command = msg.get("type") if isinstance(msg, dict) else None
                except TimeoutError:
                    if result and event["photo"]:
                        command = "clear"
                except ValueError:
                    await ws.close(code=1003)
                    return
        except WebSocketDisconnect:
            return
