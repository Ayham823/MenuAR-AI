"""Removal of captures and dishes, file cleanup and recovery after a restart."""

import logging
import re
import shutil
from contextlib import closing
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from threading import Lock

from backend import product_log as log
from backend.product_server import check, find, now, save
from backend.product_store import connect

logger = logging.getLogger(__name__)
IDENT = re.compile("[0-9a-f]{32}")
# A request and the build worker may clean up at the same moment.
CLEANING = Lock()
IDLE_HOURS = 24
# What is stored for one capture besides its entry in the account.
TABLES = (
    "frames", "withdrawn", "originals", "sequence", "events", "decisions", "log", "execution",
)  # fmt: skip


def remove(db, s, key, whole_dish):
    if whole_dish:
        dish = find(s["dishes"], key)
        ids = {row["id"] for row in s["sessions"] if row["dishId"] == key}
    else:
        session = find(s["sessions"], key)
        dish = find(s["dishes"], session["dishId"])
        ids = {key}
    jobs = [job for job in s["jobs"] if job["sessionId"] in ids]
    check(all(j["status"] not in ("queued", "running") for j in jobs), 409, "build_running")
    models = [
        model
        for model in s["models"]
        if model["sessionId"] in ids or (whole_dish and model["dishId"] == key)
    ]
    for ident in ids | {j["id"] for j in jobs}:
        db.execute("INSERT OR IGNORE INTO product_cleanup VALUES('run',?)", (ident,))
    for sid in ids:  # the log allows this only for a capture that is on the cleanup list
        for table in TABLES:
            db.execute(f"DELETE FROM product_{table} WHERE sid=?", (sid,))
    for model in models:
        drop_model(db, s, model)
    s["jobs"] = [j for j in s["jobs"] if j not in jobs]
    s["sessions"] = [row for row in s["sessions"] if row["id"] not in ids]
    if whole_dish:
        for image in dish["images"]:
            forget_image(db, s, image["id"])
        s["dishes"].remove(dish)


def drop_model(db, s, model):
    mid = model["id"]
    for dish in s["dishes"]:
        if dish["approvedModelId"] == mid:
            dish["approvedModelId"] = None
    for job in s["jobs"]:
        if job["modelId"] == mid:
            job["modelId"] = None
    db.execute("DELETE FROM assets WHERE id=? AND email=?", (mid, s["account"]["email"]))
    db.execute("INSERT OR IGNORE INTO product_cleanup VALUES('model',?)", (mid,))
    forget_poster(db, s, model)
    s["models"].remove(model)


def forget_poster(db, s, model):
    if model["assets"].get("posterUrl"):
        forget_image(db, s, model["assets"]["posterUrl"].rpartition("/")[2])
        model["assets"]["posterUrl"] = None


def forget_image(db, s, ident):
    """Delete an image row. A restaurant cover that shows it is cleared too."""
    branding = s["restaurant"]["branding"]
    if (branding["coverImageUrl"] or "").endswith("/" + ident):
        branding["coverImageUrl"] = None
    db.execute("DELETE FROM product_images WHERE id=? AND email=?", (ident, s["account"]["email"]))


def inside(root, path):
    return not (
        path.is_symlink()
        or path.is_junction()
        or path.resolve().parent != root.resolve() / path.parent.name
    )


# Every folder in which the E06 observer keeps something about one capture.
NOTES = ("live", "sessions", "decisions", "perception", "feedback")


def cleanup(database, root):
    """Delete files of removed records. Returns how many are left for the next try.

    Windows refuses to delete a file that is being sent to a phone. The record is already gone
    then, so the file stays on the list and the build worker tries again.
    """
    with CLEANING, closing(connect(database)) as db:
        rows = db.execute("SELECT kind,id FROM product_cleanup").fetchall()
        left = 0
        for kind, key in rows:
            folder = "runs" if kind == "run" else "assets"
            endings = (".glb", ".usdz", ".glb.gz", "-m.glb", "-m.usdz", "-m.glb.gz")
            names = [key] if kind == "run" else [key + end for end in endings]
            try:
                if not IDENT.fullmatch(key) or kind not in ("run", "model"):
                    raise ValueError("Invalid stored id")
                for path in (root / folder / name for name in names):
                    if not inside(root, path):
                        raise ValueError("Unexpected product storage path")
                    if kind == "run" and path.is_dir():
                        shutil.rmtree(path)
                    elif kind == "model":
                        path.unlink(missing_ok=True)
                if kind == "run":
                    # Notes of the optional E06 observer about a deleted capture.
                    note = sha256(key.encode()).hexdigest() + ".json"
                    for place in NOTES:
                        (root / "e06" / place / note).unlink(missing_ok=True)
            except (OSError, ValueError) as error:
                left += 1
                logger.warning("Kept %s %s for a later cleanup: %s", kind, key, error)
                continue
            with db:
                db.execute("DELETE FROM product_cleanup WHERE kind=? AND id=?", (kind, key))
        return left


def end_forgotten(database):
    """End captures that nobody touched for a day. Their photos stay, and they can be continued."""
    from backend.product_capture import move
    from backend.product_queue import states

    limit = (datetime.now(UTC) - timedelta(hours=IDLE_HOURS)).isoformat()

    def forgotten(state):
        # Captures from before this rule existed have no such field and stay as they are.
        return [
            row
            for row in state["sessions"]
            if row["status"] in ("active", "paused")
            and "activeMs" in row
            and datetime.fromisoformat(row["updatedAt"]) < datetime.fromisoformat(limit)
        ]

    with closing(connect(database)) as db, db:
        if not any(forgotten(state) for state in states(db)):
            return
        db.commit()
        db.execute("BEGIN IMMEDIATE")
        for state in states(db):
            rows = forgotten(state)
            for session in rows:
                move(db, session, "incomplete", log.LIMIT, detail="time_limit")
            if rows:
                save(db, state)


def recover(root):
    """Run once before the server starts, and only while no other server uses this folder."""
    from backend.product_queue import fail_interrupted, states

    database = root / "product.sqlite"
    with closing(connect(database)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        for state in states(db):
            if fail_interrupted(db, state, now()):
                save(db, state)
        db.execute("DELETE FROM product_queue WHERE started IS NOT NULL")
    cleanup(database, root)


class SingleServer:
    """Hold a lock file, so a second server cannot mark the builds of the first as interrupted."""

    def __init__(self, root):
        self.path = root / "server.lock"

    def __enter__(self):
        self.file = self.path.open("a+b")
        try:
            self.file.seek(0)
            try:
                import msvcrt

                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            except ImportError:
                import fcntl

                fcntl.flock(self.file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            self.file.close()
            raise SystemExit("Another product server already uses this data folder.") from error
        return self

    def __exit__(self, *_):
        self.file.close()
