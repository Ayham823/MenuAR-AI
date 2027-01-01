"""Repeat a recorded capture photo by photo through the observer and the published release.

    $env:MENUAR_E06="1"      (with bridge.py running)
    .venv/Scripts/python.exe -B integration/e06/replay.py <product.sqlite> <session ID or its start> <new file>

The database is only read. The result is an OFFLINE_REPLAY: what today's code would have said, never
what the person was told then. It holds no photo and no capture ID.
"""

import argparse
import json
import sqlite3
import sys
import time
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observer import PIN, Observer


def replay(database: Path, start: str, provider=None) -> dict:
    with closing(sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True)) as db:
        rows = db.execute(
            "SELECT sid,pos,digest,jpeg FROM product_frames WHERE substr(sid,1,?)=? ORDER BY sid,pos",
            (len(start), start),
        ).fetchall()
    if len({r[0] for r in rows}) != 1:
        raise SystemExit("Name exactly one session that has photos.")
    ident, steps = sha256(rows[0][0].encode()).hexdigest(), []
    with TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        copy, out = Path(folder) / "product.sqlite", Path(folder) / "e06"
        with closing(sqlite3.connect(copy)) as db, db:
            db.execute("CREATE TABLE product_frames(sid TEXT,pos INTEGER,digest TEXT,jpeg BLOB)")
            db.execute("CREATE TABLE owners(email TEXT,data TEXT)")
            db.execute("INSERT INTO owners VALUES('','{\"jobs\":[],\"sessions\":[]}')")
        look = Observer(copy, out, provider)
        for row in rows:
            with closing(sqlite3.connect(copy)) as db, db:
                db.execute("INSERT INTO product_frames VALUES(?,?,?,?)", row)
            began = time.perf_counter()
            look.poll()
            seconds = round(time.perf_counter() - began, 3)
            began = time.perf_counter()
            while look.look():
                pass
            looked = round(time.perf_counter() - began, 3)
            view = json.loads((out / "perception" / f"{ident}.json").read_text("utf-8"))
            answer = json.loads((out / "decisions" / f"{ident}.json").read_text("utf-8"))
            photo = json.loads((out / "sessions" / f"{ident}.json").read_text("utf-8"))["photos"]
            chosen = answer["decision"]
            steps.append(
                dict(photo=len(photo), digest=row[2], pose=photo[-1]["pose"], seconds=seconds,
                     target=chosen and chosen["targetPose"], unavailable=answer["unavailable"],
                     lookSeconds=looked, quality=view["photos"][-1]["quality"], size=view["size"],
                     limits=view["limits"] and view["limits"]["distanceLimits"])
            )  # fmt: skip
    return dict(format="menuar.e06-replay.v1", category="OFFLINE_REPLAY", pin=PIN, steps=steps)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("database", type=Path)
    parser.add_argument("session")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    found = replay(args.database, args.session)
    with args.out.open("x", encoding="utf-8") as file:  # never over an older replay
        json.dump(found, file, indent=1)
    steps = found["steps"]
    spent = sorted(s["seconds"] for s in steps)
    print(len(steps), "photos,", sum(s["target"] is not None for s in steps), "decisions,",
          "seconds median", spent[len(spent) // 2], "largest", spent[-1])  # fmt: skip


if __name__ == "__main__":
    main()
