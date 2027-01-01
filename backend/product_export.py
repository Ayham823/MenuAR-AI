"""One capture as a file: its photos, log and decisions, and a replay that checks them.

The file is private like the capture. It names no person, account or restaurant.
Replay: python -m backend.product_export CAPTURE.zip
"""

import argparse
import json
from hashlib import sha256
from tempfile import NamedTemporaryFile
from zipfile import ZIP_STORED, ZipFile

from backend import product_log

FORMAT = "menuar.capture-export.v1"
EXTENSIONS = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
MOST_BYTES = 256 * 1024**2


def write(db, session, root):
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
        manifest = dict(format=FORMAT, sessionId=sid, dataClass="private_restaurant", files=files)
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
    logged = [json.loads(item["body"]) for item in log if item["kind"] == product_log.MEASUREMENT]
    accepted = [item["sha256"] for item in logged if item["code"] is None]
    walk = bool(PRODUCT.get(session["scenario"], {}).get("walk"))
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export")
    found = replay(parser.parse_args().export)
    print(json.dumps(found, indent=1))
    raise SystemExit(0 if found["same"] else 2)
