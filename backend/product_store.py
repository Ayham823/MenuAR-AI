"""Product storage: connections, limits, use per restaurant and repeated requests."""

import json
import re
import shutil
import sqlite3
import time
from hashlib import sha256

from backend import product_execution, product_log

GIB = 1024**3
RESTAURANT_BYTES = 2 * GIB
FREE_BYTES = 2 * GIB
MAX_ACTIVE_JOBS = 3
MAX_SESSIONS = 200
MAX_DISHES = 500
KEEP_ANSWERS = 24 * 3600
REQUEST_KEY = re.compile(r"[A-Za-z0-9_-]{8,64}")


def connect(database):
    return sqlite3.connect(database, timeout=10)


def create(database):
    db = connect(database)
    try:
        # Readers, such as the live guidance, no longer wait for a photo that is being saved.
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript("""
        CREATE TABLE IF NOT EXISTS owners(email TEXT PRIMARY KEY,salt BLOB,secret BLOB,data TEXT,slug TEXT UNIQUE);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,email TEXT,expires REAL);
        CREATE TABLE IF NOT EXISTS assets(id TEXT PRIMARY KEY,email TEXT);
        CREATE TABLE IF NOT EXISTS product_cleanup(kind TEXT,id TEXT,PRIMARY KEY(kind,id));
        CREATE TABLE IF NOT EXISTS product_frames(sid TEXT,pos INTEGER,digest TEXT,jpeg BLOB,PRIMARY KEY(sid,pos));
        CREATE TABLE IF NOT EXISTS product_originals(sid TEXT,pos INTEGER,digest TEXT,media TEXT,data BLOB,PRIMARY KEY(sid,pos));
        CREATE TABLE IF NOT EXISTS product_withdrawn(sid TEXT,pos INTEGER,digest TEXT,jpeg BLOB,PRIMARY KEY(sid,pos));
        CREATE TABLE IF NOT EXISTS product_events(sid TEXT,pos INTEGER,digest TEXT,policy TEXT,action TEXT,photo TEXT,stamp TEXT,PRIMARY KEY(sid,pos));
        CREATE TABLE IF NOT EXISTS product_decisions(sid TEXT,pos INTEGER,record TEXT,PRIMARY KEY(sid,pos));
        CREATE TABLE IF NOT EXISTS product_images(id TEXT PRIMARY KEY,email TEXT,jpeg BLOB);
        CREATE TABLE IF NOT EXISTS product_sequence(sid TEXT PRIMARY KEY,seq INTEGER);
        CREATE TABLE IF NOT EXISTS product_queue(jid TEXT PRIMARY KEY,email TEXT,dish TEXT,sid TEXT,level TEXT,created REAL,started REAL);
        CREATE TABLE IF NOT EXISTS product_requests(email TEXT,key TEXT,digest TEXT,answer TEXT,stamp REAL,PRIMARY KEY(email,key));
        """)
        db.executescript(product_log.SCHEMA)
        db.executescript(product_execution.SCHEMA)
    finally:
        db.close()


def usage(db, state):
    """Bytes that belong to one restaurant. Build folders are counted by scripts.product_check."""
    email = state["account"]["email"]

    def total(table, column):
        return sum(
            db.execute(
                f"SELECT COALESCE(SUM(length({column})),0) FROM {table} WHERE sid=?", (row["id"],)
            ).fetchone()[0]
            for row in state["sessions"]
        )

    images = db.execute(
        "SELECT COALESCE(SUM(length(jpeg)),0) FROM product_images WHERE email=?", (email,)
    ).fetchone()[0]
    parts = dict(
        captureBytes=total("product_frames", "jpeg")
        + total("product_withdrawn", "jpeg")
        + total("product_originals", "data"),
        imageBytes=images,
        modelBytes=sum(
            (m["assets"].get("glbBytes") or 0) + (m["assets"].get("usdzBytes") or 0)
            for m in state["models"]
        ),
    )
    return parts | dict(usedBytes=sum(parts.values()), limitBytes=RESTAURANT_BYTES)


def room(db, state, extra):
    return usage(db, state)["usedBytes"] + extra <= RESTAURANT_BYTES


def disk_ready(root):
    return shutil.disk_usage(root).free >= FREE_BYTES


def fingerprint(method, path, payload):
    """One digest for a request, so that a key cannot be used for a different one."""
    digest = sha256(f"{method} {path}\n".encode())
    for key in sorted(payload.keys() - {"prepared"}):
        value = payload[key]
        data = value if isinstance(value, bytes) else json.dumps(value, sort_keys=True).encode()
        digest.update(f"{key}:{len(data)}:".encode() + data)
    return digest.hexdigest()


def repeated(db, email, key, digest):
    """(known, answer). A key that was used for another request raises ValueError."""
    row = db.execute(
        "SELECT digest,answer FROM product_requests WHERE email=? AND key=? AND stamp>?",
        (email, key, time.time() - KEEP_ANSWERS),
    ).fetchone()
    if row is None:
        return False, None
    if row[0] != digest:
        raise ValueError("The request key belongs to another request")
    return True, json.loads(row[1])


def remember(db, email, key, digest, answer):
    db.execute("DELETE FROM product_requests WHERE stamp<=?", (time.time() - KEEP_ANSWERS,))
    db.execute(
        "INSERT OR REPLACE INTO product_requests VALUES(?,?,?,?,?)",
        (email, key, digest, json.dumps(answer), time.time()),
    )
