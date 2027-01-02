"""Product-side intake, screening decisions, session events and reconstruction."""

import asyncio
import base64
import json
import os
import re
import sqlite3
import time
from collections import OrderedDict
from contextlib import closing
from datetime import UTC, datetime
from hashlib import sha256
from io import BytesIO
from threading import Lock

from fastapi import Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from PIL import Image, ImageOps, ImageStat
from starlette.background import BackgroundTask

from ai.contracts.capture import (
    CaptureAssessment,
    CaptureDisposition,
    CaptureEvent,
    CaptureGate,
    ImageGrid,
)
from ai.contracts.core import ArtifactRef
from ai.contracts.decision import DecisionInput
from backend import product_execution as execution
from backend import product_log as log
from backend import product_quality as quality
from backend import product_size as size
from backend import product_store as store
from backend.product_decision import Screening, automatic_capture, run
from backend.product_engines import DEFAULT, ENGINES, PRODUCT
from backend.product_server import (
    API,
    check,
    error,
    find,
    now,
    owner_model,
    save,
    signed_in,
    token_hash,
    uid,
)

SESSION_BYTES = 40 * 1024**2
ORIGINAL_BYTES = 96 * 1024**2
WAIT_SECONDS = 15
ADVICE, ADVICE_BYTES = "menuar.e06-live.v1", 16 * 1024
IMAGE_URL = re.compile(re.escape(API) + "/images/([0-9a-f]{32})")


def session_view(session):
    """Say when the engine's minimum is met. This makes no claim about the coverage."""
    engine = PRODUCT.get(session["scenario"])
    low = engine["minimumPhotos"] if engine else None
    return session | dict(
        minimumPhotos=low,
        maximumPhotos=engine["maximumPhotos"] if engine else None,
        corrections=session.get("corrections", []),
        readyToBuild=bool(
            engine
            and session["acceptedCount"] >= low
            and session["status"] == "incomplete"
            and not session["jobId"]
        ),
        sizeCardMm=session.get("sizeCardMm"),
        stop=session.get("stop"),
        operationalStatus=operational(session),
        activeMs=session.get("activeMs", 0)
        + (execution.clock() - session["activeSince"] if session.get("activeSince") else 0),
    )


def operational(session):
    """The state in the words of the E06 contract. It never says that research is complete by guess."""
    if session["status"] == "active":
        return "CAPTURING"
    if session["status"] == "paused":
        return session.get("pause") or log.PAUSED
    return (session.get("stop") or {}).get("status")


def move(db, session, status, reason=None, owner="product", detail=None):
    """Change the state of a capture and log it, and end a decision that waited for it."""
    if status == session["status"]:
        return
    before, stamp = session["status"], now()
    session.update(status=status, updatedAt=stamp)
    if session.get("activeSince"):
        session["activeMs"] = (
            session.get("activeMs", 0) + execution.clock() - session["activeSince"]
        )
    session["activeSince"] = execution.clock() if status == "active" else None
    session["pause"] = reason if status == "paused" else None
    if status == "active":
        session["stop"] = None
    if reason and status not in ("active", "paused"):
        session["stop"] = dict(owner=owner, status=reason, detail=detail, at=stamp)
    log.append(
        db,
        session["id"],
        log.STATE,
        before=before,
        after=status,
        reason=reason,
        detail=detail,
        acceptedCount=session["acceptedCount"],
    )
    execution.settle(db, session)


def full(db, session, detail):
    """End a capture that cannot take another photo. Those it has stay, and it can be continued."""
    check(session["status"] == "active", 409, "capture_not_active")
    move(db, session, "incomplete", log.LIMIT, detail=detail)
    return session_view(session)


def resume(db, s, session):
    """Take more photos after the capture ended, also after a build. Earlier builds stay as they are.

    The person starts this. Nothing here says that more photos are needed.
    """
    check(session["status"] in ("incomplete", "completed"), 409, "capture_not_ended")
    jobs = [job for job in s["jobs"] if job["sessionId"] == session["id"]]
    check(all(job["status"] not in ("queued", "running") for job in jobs), 409, "build_running")
    engine = PRODUCT.get(session["scenario"])
    check(engine, 409, "engine_gone")
    check(session["acceptedCount"] < engine["maximumPhotos"], 409, "engine_photo_limit")
    session.setdefault("corrections", []).append(
        dict(after=session["jobId"], acceptedCount=session["acceptedCount"], at=now())
    )
    session.update(jobId=None, plannedCount=engine["maximumPhotos"])
    log.append(db, session["id"], log.CORRECTION, **session["corrections"][-1])
    move(db, session, "active", "USER_CONTINUED")
    return session_view(session)


def withdraw(db, session, pos):
    """Take an accepted photo out of the capture. The photo and its log entries stay stored."""
    sid = session["id"]
    check(session["status"] in ("active", "paused"), 409, "capture_not_active")
    row = db.execute(
        "SELECT digest FROM product_frames WHERE sid=? AND pos=?", (sid, pos)
    ).fetchone()
    check(row, 404)
    # An earlier build used the photos that were there then. They stay, so its evidence holds.
    used = (session.get("corrections") or [{}])[-1].get("acceptedCount", 0)
    before = db.execute(
        "SELECT COUNT(*) FROM product_frames WHERE sid=? AND pos<?", (sid, pos)
    ).fetchone()[0]
    check(before >= used, 409, "photo_in_build")
    db.execute(
        "INSERT INTO product_withdrawn SELECT sid,pos,digest,jpeg FROM product_frames "
        "WHERE sid=? AND pos=?",
        (sid, pos),
    )
    db.execute("DELETE FROM product_frames WHERE sid=? AND pos=?", (sid, pos))
    session["stateRevision"] = session.get("stateRevision", session["acceptedCount"]) + 1
    session.update(acceptedCount=session["acceptedCount"] - 1, updatedAt=now())
    log.append(db, sid, log.WITHDRAWN, position=pos, sha256=row[0])
    execution.settle(db, session)
    return session_view(session)


def normalize(body):
    """An oriented JPEG without metadata, at most 1600 px wide or high."""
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


def screen(db, session, body, provider=None):
    check(session["status"] == "active", 409, "capture_not_active")
    # The request handler has already decoded the photo, before it took the write lock.
    jpeg, size, measured = body["prepared"]
    sid = session["id"]
    digest = sha256(jpeg).hexdigest()
    answers = execution.claim(db, session, body.get("decisionId"), body.get("pose"))
    place = None
    if not answers and body.get("pose") is not None:
        from backend.product_field import place as placed

        place = placed(body["pose"])
    rows = db.execute(
        "SELECT digest,length(jpeg) FROM product_frames WHERE sid=? ORDER BY pos", (sid,)
    ).fetchall()
    if sum(r[1] for r in rows) + len(jpeg) > SESSION_BYTES:
        return full(db, session, "capture_too_large")
    code = None
    if measured["light"] == "bad":
        code = "improve_light"
    elif min(size) < 96 or measured["contrast"] < 5:
        code = "tracking_lost"
    elif any(r[0] == digest for r in rows):
        code = "extra_view"
    elif measured["focus"] == "bad":
        code = "too_blurry"
    elif rows:
        before = db.execute(
            "SELECT jpeg FROM product_frames WHERE sid=? ORDER BY pos DESC LIMIT 1", (sid,)
        ).fetchone()[0]
        moved, overlap, repeat = quality.compare(
            before, jpeg, bool(PRODUCT.get(session["scenario"], {}).get("walk"))
        )
        measured.update(movement=moved, overlap=overlap)
        if repeat:
            code = "extra_view"
    view = measured["foodView"]
    if not code and answers and view["state"] == "cut_off":
        # Research asked for a view of the dish. An ordinary photo is kept and carries the finding.
        code = "farther"
    accepted = not code
    iid = uid()
    if view["quality"]:
        view["quality"]["imageId"] = iid
    if view["food"]:
        view["food"].update(imageId=iid, foodId=session["dishId"])
    # Withdrawn photos keep their numbers, so these do not follow from the counts.
    index = 1 + last_position(db, "product_events", sid, 0)
    pos = 1 + max(last_position(db, f"product_{t}", sid, -1) for t in ("frames", "withdrawn"))
    event = CaptureEvent(
        sid, iid, index, datetime.now(UTC), ArtifactRef(iid, digest), ImageGrid(*size)
    )
    assessment = CaptureAssessment(
        event,
        CaptureGate.SCREENING,
        CaptureDisposition.REJECTED if code else CaptureDisposition.ACCEPTED,
        code or "screened",
    )
    last = accepted and len(rows) + 1 == session["plannedCount"]
    result, record = run(DecisionInput(assessment, None, None, ()), Screening(code, last), provider)
    if accepted:
        db.execute("INSERT INTO product_frames VALUES(?,?,?,?)", (sid, pos, digest, jpeg))
        keep_original(db, sid, pos, body, measured)
        session["stateRevision"] = session.get("stateRevision", session["acceptedCount"]) + 1
        session["acceptedCount"] += 1
    else:
        session["rejectedCount"] += 1
    session["updatedAt"] = now()
    photo = dict(
        id=iid,
        viewpointId=str(pos),
        disposition=assessment.disposition.value,
        code=code,
        quality=measured,
        answers=answers,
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
    db.execute(
        "INSERT INTO product_decisions VALUES(?,?,?)",
        (sid, index, json.dumps(record | dict(quality=measured, imageId=iid))),
    )
    log.append(
        db,
        sid,
        log.MEASUREMENT,
        imageId=iid,
        sha256=digest,
        code=code,
        provider=record["provider"],
        quality=measured,
        answers=answers,
        place=place,
    )
    if accepted and answers:
        execution.event(db, sid, answers["decisionId"], "EXECUTED", captureId=iid)
    execution.settle(db, session)  # a photo that no decision asked for ends the open one
    if last:
        # The photo plan of the engine is full. This says nothing about the coverage.
        move(db, session, "incomplete", log.LIMIT, detail="photo_plan_full")
    return session_view(session)


def last_position(db, table, sid, none):
    found = db.execute(f"SELECT MAX(pos) FROM {table} WHERE sid=?", (sid,)).fetchone()[0]
    return none if found is None else found


def keep_original(db, sid, pos, body, measured):
    """Keep the uploaded file as sent, unless it carries a location or the capture is full."""
    raw = body["image"]
    media, data = quality.original(raw)
    used = db.execute(
        "SELECT COALESCE(SUM(length(data)),0) FROM product_originals WHERE sid=?", (sid,)
    ).fetchone()[0]
    kept = "kept"
    if data is None:
        kept = "not_kept_location"
    elif used + len(raw) > ORIGINAL_BYTES:
        kept, data = "not_kept_size", None
    measured["original"] = dict(
        state=kept, media=media, bytes=len(raw), sha256=sha256(raw).hexdigest()
    )
    if data is not None:
        db.execute(
            "INSERT INTO product_originals VALUES(?,?,?,?,?)",
            (sid, pos, measured["original"]["sha256"], media, data),
        )


def prepare_photo(body, capture=False):
    """Decode and measure an upload. This takes time, so it runs outside any transaction."""
    jpeg, image = normalize(body)
    stat = ImageStat.Stat(image.convert("L"))
    body["prepared"] = (
        jpeg,
        image.size,
        quality.measure(jpeg, stat.mean[0], stat.stddev[0]),
    )
    if capture:
        body["prepared"][2]["foodView"] = quality.food_view(jpeg)


def add_image(db, s, body):
    jpeg = body["prepared"][0]
    alt = body.get("alt", "")
    check(isinstance(alt, str) and len(alt) <= 500)
    check(store.room(db, s, len(jpeg)), 413, "storage_full")
    iid = uid()
    db.execute("INSERT INTO product_images VALUES(?,?,?)", (iid, s["account"]["email"], jpeg))
    return dict(id=iid, url=API + "/images/" + iid, alt=alt, source="restaurant_upload")


SMALL, SMALL_LOCK = OrderedDict(), Lock()


def smaller(ident, width, jpeg):
    """A narrow copy for menus. An image never changes under its id, so recent ones are kept."""
    key = ident, width
    with SMALL_LOCK:
        if key in SMALL:
            SMALL.move_to_end(key)
            return SMALL[key]
    with Image.open(BytesIO(jpeg)) as image:
        if image.width <= width:
            return jpeg
        image.thumbnail((width, 4 * width))
        out = BytesIO()
        image.save(out, "JPEG", quality=82, optimize=True)
    with SMALL_LOCK:
        SMALL[key] = out.getvalue()
        while len(SMALL) > 300:
            SMALL.popitem(last=False)
        return SMALL[key]


def set_cover(db, s, url):
    """Show one of the restaurant's own images, and drop an old one that nothing else uses."""
    from backend.product_lifecycle import forget_image

    email = s["account"]["email"]
    branding = s["restaurant"]["branding"]
    if url is not None:
        match = IMAGE_URL.fullmatch(url)
        check(match, 422, "not_your_image")
        own = db.execute(
            "SELECT 1 FROM product_images WHERE id=? AND email=?", (match[1], email)
        ).fetchone()
        check(own, 422, "not_your_image")
    old = branding["coverImageUrl"]
    branding["coverImageUrl"] = url
    if old and old != url:
        ident = old.rpartition("/")[2]
        posters = [m["assets"].get("posterUrl") for m in s["models"]]
        if old not in posters and not any(
            i["id"] == ident for d in s["dishes"] for i in d["images"]
        ):
            forget_image(db, s, ident)


def frames(db, session, rest):
    """The accepted photos of a capture, for the restaurant that took them."""
    sid = session["id"]
    if rest == ["frames"]:
        names = {}
        for (photo,) in db.execute(
            "SELECT photo FROM product_events WHERE sid=? ORDER BY pos", (sid,)
        ):
            photo = json.loads(photo)
            if photo["disposition"] == "accepted":
                names[int(photo["viewpointId"])] = photo
        rows = db.execute("SELECT pos FROM product_frames WHERE sid=? ORDER BY pos", (sid,))
        return [
            dict(
                id=names[pos]["id"] if pos in names else f"{sid}-{pos}",
                url=f"{API}/capture-sessions/{sid}/frames/{pos}",
                position=pos,
                quality=names.get(pos, {}).get("quality"),
            )
            for (pos,) in rows
        ]
    check(len(rest) == 2 and rest[0] == "frames" and rest[1].isascii() and rest[1].isdigit(), 404)
    row = db.execute(
        "SELECT jpeg FROM product_frames WHERE sid=? AND pos=?", (sid, int(rest[1][:4]))
    ).fetchone()
    check(row, 404)
    return Response(
        row[0], media_type="image/jpeg", headers={"Cache-Control": "private, max-age=300"}
    )


def process(db, req, s, method, path, b, root):
    parts = path.split("/")
    key = parts[1] if len(parts) > 1 else None
    email = s["account"]["email"]
    if method == "DELETE" and len(parts) == 2 and parts[0] in ("dishes", "capture-sessions"):
        from backend.product_lifecycle import remove

        remove(db, s, key, parts[0] == "dishes")
        req.state.purge = True
        return Response(status_code=204)
    if method == "DELETE" and path == f"models/{key}":
        from backend.product_lifecycle import drop_model

        model = find(s["models"], key)
        check(all(d["approvedModelId"] != key for d in s["dishes"]), 409, "model_in_use")
        drop_model(db, s, model)
        req.state.purge = True
        return Response(status_code=204)
    if method == "POST" and path == f"models/{key}/poster":
        from backend.product_lifecycle import forget_poster

        model = find(s["models"], key)
        url = add_image(db, s, b)["url"]
        forget_poster(db, s, model)
        model["assets"]["posterUrl"] = url
        return owner_model(model)
    if method == "PUT" and path == f"models/{key}/measurement":
        model = find(s["models"], key)
        length = b.get("lengthM")
        low, high = size.LENGTH_M
        check(type(length) in (int, float) and low <= length <= high, 422, "length_range")
        check(model["measurement"]["dimensionsM"]["value"], 409, "no_size_card")
        card_mm = find(s["sessions"], model["sessionId"])["sizeCardMm"]
        model["measurement"] = size.confirm(model["measurement"], length, card_mm)
        size.serve(model, root, API)
        return owner_model(model)
    if method == "GET" and path == "storage":
        return store.usage(db, s)
    if method == "PUT" and path == "restaurant" and isinstance(b.get("branding"), dict):
        set_cover(db, s, b["branding"].get("coverImageUrl"))
        return None
    if path == "restaurant/cover" and method in ("POST", "DELETE"):
        set_cover(db, s, add_image(db, s, b)["url"] if method == "POST" else None)
        return s["restaurant"]
    if parts[0] == "dishes" and len(parts) >= 3 and parts[2] in ("images", "cover"):
        dish = find(s["dishes"], key)
        images = dish["images"]
        if method == "POST" and path == f"dishes/{key}/images":
            check(len(images) < 24, 409, "too_many_images")
            item = add_image(db, s, b)
            images.append(item)
            return item
        if method == "DELETE" and len(parts) == 4 and parts[2] == "images":
            images.remove(find(images, parts[3]))
            from backend.product_lifecycle import forget_image

            forget_image(db, s, parts[3])
            return Response(status_code=204)
        if method == "PUT" and path == f"dishes/{key}/cover":
            item = find(images, b["imageId"])
            images.remove(item)
            images.insert(0, item)
            return dish
    if method == "POST" and path == "capture-sessions":
        dish = find(s["dishes"], b["dishId"])
        stamp = now()
        level = b.get("engine", DEFAULT)
        check(level in ENGINES)
        card_mm = b.get("sizeCardMm")
        if card_mm is not None:
            check(PRODUCT[level]["sizeCard"], 422, "size_card_not_supported")
            low, high = size.CARD_MM
            check(type(card_mm) in (int, float) and low <= card_mm <= high, 422, "size_card_range")
        check(len(s["sessions"]) < store.MAX_SESSIONS, 409, "too_many_captures")
        session = dict(
            id=uid(),
            dishId=dish["id"],
            status="active",
            scenario=level,
            plannedCount=PRODUCT[level]["recommendedPhotos"],
            acceptedCount=0,
            rejectedCount=0,
            stateRevision=0,  # grows with every change of the accepted photos
            createdAt=stamp,
            updatedAt=stamp,
            jobId=None,
            sizeCardMm=card_mm,
            activeSince=execution.clock(),
            activeMs=0,
        )
        s["sessions"].insert(0, session)
        plan = dict(engine=level, plannedCount=session["plannedCount"])
        log.append(
            db, session["id"], log.STATE, before=None, after="active", format=log.FORMAT, **plan
        )
        return session_view(session)
    if method == "POST" and path == f"capture-sessions/{key}/frames":
        session = find(s["sessions"], key)
        if not store.room(db, s, len(b["prepared"][0])):
            return full(db, session, "storage_full")
        return screen(db, session, b, req.app.state.decision_provider)
    if method == "POST" and path == f"capture-sessions/{key}/decision-events":
        return execution.report(db, find(s["sessions"], key), b)
    if method == "POST" and path == f"capture-sessions/{key}/continue":
        return resume(db, s, find(s["sessions"], key))
    if method == "POST" and path in (
        f"capture-sessions/{key}/experiment",
        f"capture-sessions/{key}/records",
    ):
        from backend import product_field as field

        keep = field.experiment if parts[2] == "experiment" else field.records
        return keep(db, find(s["sessions"], key), b)
    if method == "GET" and path == f"jobs/{key}/evidence":
        from backend.product_evidence import evidence

        return evidence(db, root, s, find(s["jobs"], key))
    if method == "GET" and path == f"capture-sessions/{key}/log":
        session = find(s["sessions"], key)
        rows = log.entries(db, key)
        return dict(
            format=log.FORMAT, sessionId=session["id"], brokenAt=log.broken(key, rows), entries=rows
        )
    if method == "GET" and path == f"capture-sessions/{key}/export":
        from backend.product_export import write

        file = write(db, session_view(find(s["sessions"], key)), root, s)
        return FileResponse(
            file,
            media_type="application/zip",
            filename=f"capture-{key[:12]}.zip",
            background=BackgroundTask(os.unlink, file),
        )
    if (
        method == "POST"
        and len(parts) == 5
        and (parts[0], parts[2], parts[4]) == ("capture-sessions", "frames", "withdraw")
    ):
        check(re.fullmatch("[0-9]{1,4}", parts[3]), 404)
        return withdraw(db, find(s["sessions"], key), int(parts[3]))
    if method == "GET" and len(parts) in (3, 4) and parts[0] == "capture-sessions":
        return frames(db, find(s["sessions"], key), parts[2:])
    if method == "PATCH" and path == f"capture-sessions/{key}":
        session = find(s["sessions"], key)
        check(
            session["status"] in ("active", "paused")
            and b["status"] in ("active", "paused", "cancelled", "incomplete"),
            409,
        )
        ends = dict(incomplete=log.FINISHED, cancelled=log.CANCELLED, paused=log.PAUSED)
        if b["status"] == "paused" and b.get("reason") is not None:
            check(b["reason"] in log.PAUSES)
            ends["paused"] = b["reason"]
        status = b["status"]
        if status == "cancelled" and session.get("corrections"):
            status = "incomplete"  # the photos of the earlier builds stay usable
        move(db, session, status, ends.get(b["status"]))
        return session_view(session)
    if method == "POST" and path == f"jobs/{key}/cancel":
        job = find(s["jobs"], key)
        check(job["status"] in ("queued", "running"), 409)
        job.update(status="cancelled", finishedAt=now())
        # A waiting job never starts. A running one is stopped by the worker.
        db.execute("DELETE FROM product_queue WHERE jid=? AND started IS NULL", (key,))
        return job
    if method == "POST" and (path == "jobs" or path == f"jobs/{key}/retry"):
        prior = find(s["jobs"], key) if key else None
        session = find(s["sessions"], prior["sessionId"] if prior else b["sessionId"])
        engine = PRODUCT.get(session["scenario"])
        check(engine and session["acceptedCount"] >= engine["minimumPhotos"], 409, "too_few_photos")
        if prior:
            check(prior["status"] in ("failed", "cancelled") and session["jobId"] == key, 409)
        else:
            check(not session["jobId"] and session["status"] == "incomplete", 409)
        from backend import product_queue as queue

        check(queue.active(s) < store.MAX_ACTIVE_JOBS, 409, "too_many_builds")
        check(store.disk_ready(root), 503, "disk_full")
        job = dict(
            id=uid(),
            dishId=session["dishId"],
            sessionId=session["id"],
            attempt=1
            + max((j["attempt"] for j in s["jobs"] if j["sessionId"] == session["id"]), default=0),
            status="queued",
            stage="prepare",
            progress=None,
            error=None,
            modelId=None,
            createdAt=now(),
            startedAt=None,
            finishedAt=None,
            diagnostics=None,
        )
        session["jobId"] = job["id"]
        s["jobs"].insert(0, job)
        queue.add(db, job, email, session["scenario"])
        req.state.work = True
        return job
    return None


def execute(root, email, dish, sid, jid, level, waited=None, stopping=lambda: False):
    """Run one claimed job. The worker calls this for one job at a time."""
    import logging

    from backend.playground import cancelled, prepare
    from backend.product_rebuild import Interrupted, Progress, finish

    log = logging.getLogger(__name__)
    with closing(store.connect(root / "product.sqlite")) as db:
        progress = Progress(db, email, jid, stopping)
        try:
            if not progress.begin():
                return
            folder = root / "runs" / jid
            folder.mkdir(parents=True)
            data = []
            for jpeg, digest in db.execute(
                "SELECT jpeg,digest FROM product_frames WHERE sid=? ORDER BY pos", (sid,)
            ):
                if sha256(jpeg).hexdigest() != digest:
                    raise ValueError("Changed frame")
                data.append(base64.b64encode(jpeg).decode())
            state = progress.state()
            if state is None or len(data) != find(state["sessions"], sid)["acceptedCount"]:
                raise ValueError("Missing frame")
            walk = PRODUCT[level]["walk"]
            side = walk["longestSide"] if walk else 1600
            images = prepare(data, folder, most=PRODUCT[level]["maximumPhotos"], side=side)
            token = cancelled.set(progress.stopped)
            try:
                finish(
                    db, root, email, dish, sid, jid, uid(), folder, level, images, progress, waited
                )
            finally:
                cancelled.reset(token)
        except Interrupted:
            progress.fail("server_restarted")
        except Exception:
            log.exception("Product job failed %s", jid)
            progress.fail(None)
        finally:
            if progress.state() is None or not progress.known():
                # The capture was deleted while the engine was stopping.
                with db:
                    db.execute("INSERT OR IGNORE INTO product_cleanup VALUES('run',?)", (jid,))


def advice_file(database, sid):
    """Where the optional E06 observer leaves its advice. None unless MENUAR_E06=1."""
    if os.environ.get("MENUAR_E06") != "1":
        return None
    return database.parent / "e06" / "live" / (sha256(sid.encode()).hexdigest() + ".json")


def advice_time(file):
    try:
        return file.stat().st_mtime_ns if file else None
    except OSError:
        return None


def advice(file, accepted):
    """(advice, its exact text) about exactly these photos. It steers nothing."""
    try:
        with file.open("rb") as source:
            raw = source.read(ADVICE_BYTES + 1)
        found = json.loads(raw) if len(raw) <= ADVICE_BYTES else None
        fits = found["format"] == ADVICE and found["acceptedCount"] == accepted
        return (found, raw.decode("utf-8")) if fits else (None, None)
    except (AttributeError, OSError, ValueError, TypeError, KeyError, RecursionError):
        return None, None


def as_list(mark):
    return json.loads(json.dumps(mark))


def snapshot(database, token, sid, previous, command):
    """The next guidance event, None when nothing changed, or False when access ended."""

    def current(db):
        row = db.execute(
            "SELECT data FROM owners JOIN sessions USING(email) WHERE token=? AND expires>?",
            (token, time.time()),
        ).fetchone()
        s = json.loads(row[0]) if row else None
        session = s and next((x for x in s["sessions"] if x["id"] == sid), None)
        return (s, session) if session and session["status"] != "cancelled" else (None, None)

    def state(db, session):
        count = last_position(db, "product_events", sid, 0)
        revision = execution.captures(db, session)[0]
        mark = execution.mark(db, database, sid)
        return count, session["status"], advice_time(file), mark, revision

    file = advice_file(database, sid)

    with closing(store.connect(database)) as db, db:
        # Most checks find nothing new, and reading does not hold up a photo that is being saved.
        s, session = current(db)
        if session is None:
            return False
        if previous and as_list(previous) == as_list(state(db, session)) and not command:
            return None
        db.commit()
        db.execute("BEGIN IMMEDIATE")
        s, session = current(db)
        if session is None:
            return False
        if command in ("pause", "resume") and session["status"] in ("active", "paused"):
            pause = command == "pause"
            move(db, session, *(("paused", log.PAUSED) if pause else ("active",)))
            save(db, s)
        if execution.receive(db, session, database):
            move(db, session, "incomplete", log.RESEARCH, "research")
            save(db, s)
        revision, digest = execution.captures(db, session)
        n = session["acceptedCount"]
        marker = count, *_ = state(db, session)
        row = db.execute(
            "SELECT action,photo FROM product_events WHERE sid=? ORDER BY pos DESC LIMIT 1", (sid,)
        ).fetchone()
        last = json.loads(row[1]) if row else None
        photo = last if previous and previous[0] != count else None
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
        measured = (last or {}).get("quality") or {}
        experimental, raw = advice(file, n)
        if raw is not None:
            shown = dict(acceptedCount=n, sequence=seq, writtenNs=marker[2])
            log.decision(db, sid, raw, shown)
        pose = dict(value=None, knowledge="unknown", reason="No calibrated camera position")
        return marker, dict(
            sessionId=sid,
            sequence=seq,
            action=action,
            code=code,
            photo=photo,
            pose=pose,
            target=None,
            # Photos in order. Where the phone was is not measured, so no angle is given.
            viewpoints=[
                dict(
                    id=str(i),
                    azimuthDeg=None,
                    elevationDeg=None,
                    state="accepted" if i < n else "missing",
                )
                for i in range(session["plannedCount"])
            ],
            distance="unknown",
            height="unknown",
            sharpness=measured.get("focus", "unknown"),
            light=measured.get("light", "unknown"),
            countdown=None,
            automaticCapture=automatic_capture(pose, action, None),
            experimental=experimental,
            # A research decision names these two, so an answer about older photos is not followed.
            stateRevision=revision,
            capturesSha256=digest,
            serverTime=execution.clock(),
            research=execution.shown(db, session, database),
        )


def parsed(text):
    """The place in the events that an earlier answer named, or ValueError."""
    found = json.loads(text)
    if not isinstance(found, list) or len(found) != 5 or type(found[0]) is not int:
        raise ValueError("Unknown mark")
    return tuple(found)


def install(app, database):
    @app.get(API + "/capture-sessions/{sid}/guidance")
    async def wait_for_guidance(req: Request, sid: str, after: str | None = None):
        """The same events over ordinary HTTP, for a browser that refuses the socket."""
        token = token_hash(req.cookies.get("product_session", ""))
        try:
            marker = parsed(after) if after else None
        except (ValueError, RecursionError):
            return error(422, "unknown_mark")
        end = time.monotonic() + WAIT_SECONDS
        while True:
            try:
                result = await asyncio.to_thread(snapshot, database, token, sid, marker, None)
            except sqlite3.OperationalError:
                return error(503)
            if result is False:
                known = await asyncio.to_thread(signed_in, database, token)
                return error(404) if known else error(401, "signed_out")
            if result:
                return dict(mark=json.dumps(result[0]), event=result[1])
            if time.monotonic() >= end or await req.is_disconnected():
                return Response(status_code=204)
            await asyncio.sleep(0.25)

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
