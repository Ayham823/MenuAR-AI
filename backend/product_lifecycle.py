"""Local session removal and interrupted job recovery for a single product worker."""

import json
import re
import shutil
import sqlite3
from contextlib import closing

from backend.product_server import check, find, now, save


def remove(db, s, key, whole_dish):
    if whole_dish:
        dish = find(s["dishes"], key)
        ids = {row["id"] for row in s["sessions"] if row["dishId"] == key}
    else:
        session = find(s["sessions"], key)
        dish = find(s["dishes"], session["dishId"])
        ids = {key}
    jobs = [job for job in s["jobs"] if job["sessionId"] in ids]
    check(all(j["status"] not in ("queued", "running") for j in jobs), 409)
    models = [
        model
        for model in s["models"]
        if model["sessionId"] in ids or (whole_dish and model["dishId"] == key)
    ]
    email = s["account"]["email"]
    for sid in ids:
        db.execute("DELETE FROM product_frames WHERE sid=?", (sid,))
        db.execute("DELETE FROM product_sequence WHERE sid=?", (sid,))
        db.execute("DELETE FROM product_events WHERE sid=?", (sid,))
    for ident in ids | {j["id"] for j in jobs}:
        db.execute("INSERT OR IGNORE INTO product_cleanup VALUES('run',?)", (ident,))
    for model in models:
        mid = model["id"]
        if dish["approvedModelId"] == mid:
            dish["approvedModelId"] = None
        db.execute("DELETE FROM assets WHERE id=? AND email=?", (mid, email))
        db.execute("INSERT OR IGNORE INTO product_cleanup VALUES('model',?)", (mid,))
    s["models"] = [m for m in s["models"] if m not in models]
    s["jobs"] = [j for j in s["jobs"] if j not in jobs]
    s["sessions"] = [row for row in s["sessions"] if row["id"] not in ids]
    if whole_dish:
        for image in dish["images"]:
            db.execute("DELETE FROM product_images WHERE id=? AND email=?", (image["id"], email))
        s["dishes"].remove(dish)


def cleanup(database, root):
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        for kind, key in db.execute("SELECT kind,id FROM product_cleanup").fetchall():
            if not re.fullmatch("[0-9a-f]{32}", key):
                raise ValueError("Invalid stored id")
            paths = (
                [root / "runs" / key]
                if kind == "run"
                else [root / "assets" / (key + ext) for ext in (".glb", ".usdz")]
            )
            for path in paths:
                if (
                    path.is_symlink()
                    or path.is_junction()
                    or path.resolve().parent != root.resolve() / path.parent.name
                ):
                    raise ValueError("Unexpected product storage path")
                if kind == "run" and path.is_dir():
                    shutil.rmtree(path)
                elif kind == "model":
                    path.unlink(missing_ok=True)
            db.execute("DELETE FROM product_cleanup WHERE kind=? AND id=?", (kind, key))


def recover(root):
    database = root / "product.sqlite"
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        for (data,) in db.execute("SELECT data FROM owners").fetchall():
            state = json.loads(data)
            changed = False
            for job in state["jobs"]:
                if job["status"] in ("queued", "running"):
                    job.update(
                        status="failed",
                        finishedAt=now(),
                        error=dict(
                            code="engine_unavailable", reason="server_restarted", retryable=True
                        ),
                    )
                    changed = True
            if changed:
                save(db, state)
    cleanup(database, root)
