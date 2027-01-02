"""One capture as a file: its photos, log, decisions and builds, and a replay that checks them.

The file is private like the capture. It names no person, account or restaurant.
Replay:   python -m backend.product_export CAPTURE.zip
Timeline: python -m backend.product_export CAPTURE.zip --timeline
"""

import argparse
import json
from datetime import datetime
from hashlib import sha256
from tempfile import NamedTemporaryFile
from zipfile import ZIP_STORED, ZipFile

from backend import product_log

FORMAT = "menuar.capture-export.v1"
EXTENSIONS = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
MOST_BYTES = 1024**3


# What each part is, so that a later reader never takes one kind of position for another.
CONTENTS = {
    "photos/": "Accepted photos in order, turned upright and without metadata",
    "withdrawn/": "Accepted photos that the person took back. No later build uses them",
    "originals/": "The same photos as the phone sent them, where they were kept",
    "events.json": "Every photo with its measured quality, refused ones too",
    "decisions.json": "The product's own screening of each photo, no research decision",
    "log.json": "States, live decisions with their exact text, positions of the phone and builds",
    "session.json": "The capture at the time of the export",
    "notes/sessions.json": "ESTIMATED_POSE: positions computed from the stored photos",
    "notes/decisions.json": "The last answer of the research provider, with the calibration",
    "notes/perception.json": "Food, photo quality and limits measured from the stored photos",
    "notes/feedback.json": "What was offered to research about the build",
    "builds/": "RECONSTRUCTED_POSE: models and their geometry checks, refused ones too",
}


def builds(db, root, state, sid):
    from fastapi import HTTPException

    from backend.product_evidence import evidence

    for job in state["jobs"] if state else ():
        if job["sessionId"] != sid:
            continue
        place = f"builds/{job['attempt']:02d}-{job['id'][:8]}"
        try:
            found = evidence(db, root, state, job)
        except HTTPException:  # still running, cancelled or never started
            continue
        yield place + "/evidence.json", json.dumps(found).encode()
        for model in sorted((root / "runs" / job["id"]).glob("*/output/*.glb")):
            yield f"{place}/{model.name}", model.read_bytes()


def write(db, session, root, state=None):
    """Write the export into a temporary file and return its path."""
    sid, files = session["id"], {}
    with (
        NamedTemporaryFile(dir=root, prefix="export-", suffix=".zip", delete=False) as out,
        ZipFile(out, "w", ZIP_STORED) as archive,
    ):

        def add(name, data):
            archive.writestr(name, data)
            files[name] = dict(bytes=len(data), sha256=sha256(data).hexdigest())

        for pos, jpeg in db.execute(
            "SELECT pos,jpeg FROM product_frames WHERE sid=? ORDER BY pos", (sid,)
        ):
            add(f"photos/{pos:03d}.jpg", jpeg)
        for pos, jpeg in db.execute(
            "SELECT pos,jpeg FROM product_withdrawn WHERE sid=? ORDER BY pos", (sid,)
        ):
            add(f"withdrawn/{pos:03d}.jpg", jpeg)
        for pos, media, data in db.execute(
            "SELECT pos,media,data FROM product_originals WHERE sid=? ORDER BY pos", (sid,)
        ):
            add(f"originals/{pos:03d}.{EXTENSIONS.get(media, 'bin')}", data)
        for name, table, column in (
            ("events", "product_events", "photo"),
            ("decisions", "product_decisions", "record"),
        ):
            rows = db.execute(f"SELECT {column} FROM {table} WHERE sid=? ORDER BY pos", (sid,))
            add(name + ".json", json.dumps([json.loads(row[0]) for row in rows]).encode())
        add("log.json", json.dumps(product_log.entries(db, sid)).encode())
        add("session.json", json.dumps(session).encode())
        note = sha256(sid.encode()).hexdigest() + ".json"
        for name in ("sessions", "decisions", "perception", "feedback"):
            try:
                add(f"notes/{name}.json", (root / "e06" / name / note).read_bytes())
            except OSError:
                pass  # the optional research bridge was not running
        for name, data in builds(db, root, state, sid):
            add(name, data)
        manifest = dict(
            format=FORMAT,
            sessionId=sid,
            dataClass="private_restaurant",
            contents=CONTENTS,
            files=files,
        )
        archive.writestr("manifest.json", json.dumps(manifest, indent=1))
    return out.name


def replay(path):
    """Check every file and the log, then judge the accepted photos again in their order."""
    from backend import product_quality as quality
    from backend.product_engines import PRODUCT

    with ZipFile(path) as archive:
        if sum(item.file_size for item in archive.infolist()) > MOST_BYTES:
            raise ValueError("The export is too large")
        manifest = json.loads(archive.read("manifest.json"))
        if manifest["format"] != FORMAT:
            raise ValueError("Not a capture export")
        data = {name: archive.read(name) for name in manifest["files"]}
        unknown = set(archive.namelist()) - set(data) - {"manifest.json"}
    changed = sorted(
        name
        for name, item in manifest["files"].items()
        if sha256(data[name]).hexdigest() != item["sha256"]
    )
    sid = manifest["sessionId"]
    session, log = json.loads(data["session.json"]), json.loads(data["log.json"])
    photos = [data[name] for name in sorted(data) if name.startswith("photos/")]
    walk = bool(PRODUCT.get(session["scenario"], {}).get("walk"))
    known = {
        sha256(data[name]).hexdigest(): data[name]
        for name in data
        if name.startswith(("photos/", "withdrawn/"))
    }
    accepted, repeats = [], []
    for item in log:
        body = json.loads(item["body"])
        if item["kind"] == product_log.WITHDRAWN:
            accepted.remove(body["sha256"])
        elif item["kind"] == product_log.MEASUREMENT and body["code"] is None:
            # Each photo was judged against the one that was the last at that moment.
            pair = [known.get(digest) for digest in (*accepted[-1:], body["sha256"])]
            if len(pair) == 2 and all(pair) and quality.compare(*pair, walk)[2]:
                repeats.append(len(accepted))
            accepted.append(body["sha256"])
    if not log:
        repeats = [
            place
            for place in range(1, len(photos))
            if quality.compare(photos[place - 1], photos[place], walk)[2]
        ]
    result = dict(
        sessionId=sid,
        photos=len(photos),
        decisions=sum(item["kind"] == product_log.DECISION for item in log),
        changedFiles=changed,
        unknownFiles=sorted(unknown),
        logBrokenAt=product_log.broken(sid, log),
        # A capture from before the log existed has none, which is not the same as a broken one.
        logPresent=bool(log),
        photosMatchLog=accepted == [sha256(photo).hexdigest() for photo in photos] if log else None,
        # An accepted photo that today's rules would refuse. It shows a changed rule or software.
        judgedDifferently=repeats,
    )
    result["same"] = bool(
        not changed
        and not unknown
        and not repeats
        and result["logBrokenAt"] is None
        and result["photosMatchLog"] is not False
    )
    return result


def timeline(path):
    """What happened when, and how close the phone came to each target. Nothing is recalculated."""
    with ZipFile(path) as archive:
        log = json.loads(archive.read("log.json"))
    targets, rows, lost, last = {}, [], [], None
    shown = {product_log.DECISION: "shown", product_log.REFUSED: "refused"}
    for item in log:
        body, kind = json.loads(item["body"]), item["kind"]
        row = dict(at=item["at"], kind=kind)
        if kind in shown:
            value = json.loads(body["raw"]).get("decision")
            if value:  # the older advice has no decision of its own
                targets[value["decisionId"]] = dict(
                    decisionId=value["decisionId"],
                    outcome=shown[kind],
                    strategy=value["strategy"],
                    researchVersion=value["researchVersion"],
                    target=value["targetPose"],
                    issuedAt=value["issuedAt"],
                    shownAfterMs=milliseconds(item["at"]) - value["issuedAt"],
                    states=[],
                )
                row.update(decisionId=value["decisionId"])
        elif kind == product_log.EVENT:
            row.update({k: body[k] for k in ("decisionId", "state", "reason")})
            target = targets.get(body["decisionId"])
            if target:
                target["states"].append([body["state"], item["at"], body["reason"]])
                if body["state"] == "REACHED" and "deviation" in body:
                    target.update(
                        arrivedAfterMs=milliseconds(item["at"]) - target["issuedAt"],
                        arrival=body["deviation"],
                    )
        elif kind == product_log.MEASUREMENT:
            row.update(imageId=body["imageId"], code=body["code"])
            answers = body.get("answers")
            if answers and body["code"] is None and answers["decisionId"] in targets:
                targets[answers["decisionId"]].update(
                    photo=body["imageId"], photoDeviation=answers["deviation"]
                )
        elif kind == product_log.TRACK:
            for record in body["records"]:
                rows.append(dict(kind=record["kind"]) | record)
                if record["kind"] != "pose":
                    continue
                if record["knowledge"] == "unknown":
                    last = last or record
                elif last:
                    lost.append(
                        dict(at=last["at"], ms=record["at"] - last["at"], reason=last["reason"])
                    )
                    last = None
            continue
        else:
            row.update(body)
        rows.append(row)
    if last:
        lost.append(dict(at=last["at"], ms=None, reason=last["reason"]))
    off = sorted(
        t["photoDeviation"]["directionDeg"] for t in targets.values() if "photoDeviation" in t
    )
    return dict(
        targets=list(targets.values()),
        photosAtTargets=len(off),
        directionDeg=dict(median=off[len(off) // 2], largest=off[-1]) if off else None,
        trackingLost=lost,
        refusedPhotos=[r for r in rows if r["kind"] == product_log.MEASUREMENT and r["code"]],
        events=rows,
    )


def milliseconds(stamp):
    return int(datetime.fromisoformat(stamp).timestamp() * 1000)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export")
    parser.add_argument("--timeline", action="store_true")
    args = parser.parse_args()
    if args.timeline:
        print(json.dumps(timeline(args.export), indent=1))
        raise SystemExit
    found = replay(args.export)
    print(json.dumps(found, indent=1))
    raise SystemExit(0 if found["same"] else 2)
