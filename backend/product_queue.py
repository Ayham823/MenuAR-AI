"""One build worker. Jobs wait in the database, so a restart does not lose them."""

import json
import logging
import time
from contextlib import closing
from threading import Event, Lock, Thread

from backend.product_store import connect

# One engine at a time in this process: a build uses most of the memory of a small computer.
LOCK = Lock()
IDLE_SECONDS = 20
logger = logging.getLogger(__name__)


def add(db, job, email, level):
    db.execute(
        "INSERT INTO product_queue VALUES(?,?,?,?,?,?,NULL)",
        (job["id"], email, job["dishId"], job["sessionId"], level, time.time()),
    )


def claim(database):
    with closing(connect(database)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT jid,email,dish,sid,level,created FROM product_queue WHERE started IS NULL "
            "ORDER BY created,jid LIMIT 1"
        ).fetchone()
        if row:
            db.execute("UPDATE product_queue SET started=? WHERE jid=?", (time.time(), row[0]))
        return row


def release(database, jid):
    with closing(connect(database)) as db, db:
        db.execute("DELETE FROM product_queue WHERE jid=?", (jid,))


class Worker:
    def __init__(self, database, root):
        self.database, self.root = database, root
        self.stopping, self.wake = Event(), Event()
        self.thread = None

    def start(self):
        if self.alive():
            return
        self.thread = Thread(target=self.run, name="product-builds", daemon=True)
        self.thread.start()

    def alive(self):
        return self.thread is not None and self.thread.is_alive()

    def stop(self, timeout=15):
        """End the current engine. Its job is marked as interrupted and can be started again."""
        self.stopping.set()
        self.wake.set()
        if self.thread:
            self.thread.join(timeout)

    def run(self):
        from backend.product_capture import execute
        from backend.product_lifecycle import cleanup, end_forgotten

        while not self.stopping.is_set():
            self.wake.clear()
            row = None
            try:
                with LOCK:
                    row = None if self.stopping.is_set() else claim(self.database)
                    if row:
                        jid, email, dish, sid, level, created = row
                        waited = round(max(0.0, time.time() - created), 3)
                        execute(
                            self.root, email, dish, sid, jid, level, waited, self.stopping.is_set
                        )
            except Exception:
                logger.exception("Build worker: job %s ended with an error", row and row[0])
            try:
                if row:
                    release(self.database, row[0])
                cleanup(self.database, self.root)
                end_forgotten(self.database)
            except Exception:
                logger.exception("Build worker: housekeeping failed")
                self.stopping.wait(1)
            if row is None:
                self.wake.wait(IDLE_SECONDS)


def fail_interrupted(db, state, now):
    """Jobs that no worker holds any more. Waiting jobs stay in the queue. True if changed."""
    waiting = {row[0] for row in db.execute("SELECT jid FROM product_queue WHERE started IS NULL")}
    changed = False
    for job in state["jobs"]:
        if job["status"] in ("queued", "running") and job["id"] not in waiting:
            job.update(
                status="failed",
                finishedAt=now,
                error=dict(code="engine_unavailable", reason="server_restarted", retryable=True),
            )
            changed = True
    return changed


def active(state):
    return sum(job["status"] in ("queued", "running") for job in state["jobs"])


def states(db):
    for (data,) in db.execute("SELECT data FROM owners").fetchall():
        yield json.loads(data)
