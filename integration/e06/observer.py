"""Shadow observer of real product captures. Runs in its own process and only reads.

    $env:MENUAR_E06="1"
    .venv/Scripts/python.exe -B integration/e06/bridge.py      (one terminal)
    .venv/Scripts/python.exe -B integration/e06/observer.py    (another terminal)

It opens the product database read-only, finds where each photo was taken and asks the bridge for
the next view. The product keeps its own decision. Records hold no photo, name, e-mail or raw
session ID, and are removed when the capture is deleted.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
from contextlib import closing
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import frames
import poses
from shadow import PIN, observe

from capture import sheet

FORMAT, LIVE = "menuar.e06-session.v1", "menuar.e06-live.v1"
METHOD = "support"
LOWEST = 22.0
NEAR = 8.0  # degrees; a view this close to a photo is not offered again


def grid() -> list[dict]:
    """Views as in the published PoC-01 protocol, but with the lowest ring at 22 and not 10 degrees.

    Below about 18 degrees the printed sheet is too flat in the photo to give a reliable pose.
    """
    rows = [(45.0 * i, el) for el in (LOWEST, 30.0, 50.0, 70.0) for i in range(8)] + [(0.0, 90.0)]
    return [dict(id=f"g{i}", az=az, el=el) for i, (az, el) in enumerate(rows)]


def apart(a: dict, b: dict) -> float:
    cosine = frames.direction(a["az"], a["el"]) @ frames.direction(b["az"], b["el"])
    return float(poses.np.degrees(poses.np.arccos(min(1.0, max(-1.0, cosine)))))


def decide(photos: list[dict], ask=observe) -> dict | None:
    """The bridge's answer after these photos, or None with the reason in the last photo."""
    placed = [p["view"] for p in photos if p["view"]]
    if not placed or not photos[-1]["view"]:
        return dict(status="no_pose")
    free = [g for g in grid() if all(apart(g, v) >= NEAR for v in placed)]
    if not free:
        return dict(status="no_view_left")
    started = time.perf_counter()
    _, record = ask(
        None, poses=placed + free, history=[v["id"] for v in placed], session=photos[-1]["id"]
    )
    if record["status"] != "observed":
        return dict(status=record["status"])
    answer = record["result"]
    return dict(
        status="observed",
        inputSha256=answer["inputSha256"],
        options={
            name: dict(az=o["target"]["az"], el=o["target"]["el"], score=o["score"])
            for name, o in answer["options"].items()
        },
        milliseconds=round(1000 * (time.perf_counter() - started), 1),
    )


def write(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix(".tmp")
    draft.write_text(json.dumps(value, allow_nan=False), "utf-8")
    for _ in range(20):  # Windows refuses to replace a file while someone reads it
        try:
            os.replace(draft, path)
            return
        except PermissionError:
            time.sleep(0.01)


class Observer:
    def __init__(self, database: Path, out: Path, ask=observe):
        self.database, self.out, self.ask = Path(database), Path(out), ask
        self.marks: dict[str, tuple] = {}  # digest -> marker corners and photo size
        self.done: dict[str, tuple] = {}  # sid -> digests already handled, with or without build

    def connect(self):
        return sqlite3.connect(f"{self.database.resolve().as_uri()}?mode=ro", uri=True, timeout=2)

    def poll(self) -> int:
        """Handle every capture that changed. Returns how many did."""
        changed = 0
        with closing(self.connect()) as db:
            rows = db.execute("SELECT sid,digest FROM product_frames ORDER BY sid,pos").fetchall()
            sessions: dict[str, list] = {}
            for sid, digest in rows:
                sessions.setdefault(sid, []).append(digest)
            builds = self.builds(db)
            for sid, digests in sessions.items():
                state = tuple(digests), builds.get(sid)
                if self.done.get(sid) == state:
                    continue
                for pos, digest in enumerate(digests):
                    if digest in self.marks:
                        continue
                    row = db.execute(
                        "SELECT jpeg FROM product_frames WHERE sid=? AND digest=?", (sid, digest)
                    ).fetchone()
                    if row is None or sha256(row[0]).hexdigest() != digest:
                        self.marks[digest] = ({}, (0, 0))
                        continue
                    image = poses.gray(row[0])
                    self.marks[digest] = sheet.detect(image), image.shape[::-1]
                if self.handle(sid, digests, builds.get(sid)):
                    self.done[sid] = state
                changed += 1
        self.forget(sessions)
        return changed

    def builds(self, db) -> dict[str, Path]:
        """Session -> trace of its last build. Only the two IDs leave the owner's record."""
        found = {}
        for sid, jid in db.execute(
            "SELECT json_extract(j.value,'$.sessionId'),json_extract(j.value,'$.id') "
            "FROM owners,json_each(owners.data,'$.jobs') j "
            "WHERE json_extract(j.value,'$.status')='succeeded'"
        ):
            traces = sorted((self.database.parent / "runs" / jid).glob("*/output/trace.npz"))
            if traces and sid not in found:
                found[sid] = traces[0]
        return found

    def handle(self, sid: str, digests: list[str], trace: Path | None) -> bool:
        ident = sha256(sid.encode()).hexdigest()
        names = [str(i) for i in range(len(digests))]
        placed = poses.solve(
            {n: self.marks[d][0] for n, d in zip(names, digests, strict=True)},
            {n: self.marks[d][1] for n, d in zip(names, digests, strict=True)},
        )
        if trace and all(p["knowledge"] == "unknown" for p in placed.values()):
            # the build names its photos 00.jpg, 01.jpg ... in capture order
            built = {str(int(Path(k).stem)): v for k, v in poses.reconstructed(trace).items()}
            placed |= {n: built[n] for n in names if n in built}
        path = self.out / "sessions" / f"{ident}.json"
        old = json.loads(path.read_text("utf-8")) if path.is_file() else {}
        kept = {
            p["id"]: p["shadow"]
            for p in old.get("photos", [])
            if p["digest"] == dict(zip(names, digests, strict=True)).get(p["id"])
            and p["shadow"]["status"] == "observed"
        }
        photos, ok = [], True
        for n, digest in zip(names, digests, strict=True):
            found = dict(placed[n])
            place = found.pop("station", None)
            photo = dict(id=n, digest=digest, pose=found, view=place and place.view(n))
            if place:
                photo["pose"] |= dict(
                    az=round(place.az, 2), el=round(place.el, 2), distance=round(place.distance, 3),
                    unit=place.unit, offAxisDeg=round(place.off_axis, 1),
                )  # fmt: skip
            photos.append(photo)
            # advice that was given stays as it was, although later photos sharpen the poses
            photo["shadow"] = kept.get(n) or decide(photos, self.ask)
            if photo["shadow"]["status"] in ("unavailable", "disabled"):
                ok = False  # ask again at the next look
        for before, after in zip(photos, photos[1:], strict=False):
            if before["shadow"]["status"] == "observed" and after["view"]:
                before["shadow"]["nextPhotoApartDeg"] = {
                    m: round(apart(o, after["view"]), 1)
                    for m, o in before["shadow"]["options"].items()
                }
        live = self.live(photos)
        if live["knowledge"] == "reconstructed":  # known only now, so it guided nobody
            live |= dict(state="after_build", target=None, move=None)
        write(path, dict(format=FORMAT, id=ident, pin=PIN, method=METHOD, photos=photos))
        write(self.out / "live" / f"{ident}.json", live)
        return ok

    def live(self, photos: list[dict]) -> dict:
        """Experimental advice for the next photo. Without a measured pose there is none."""
        last = photos[-1]
        pose, answer = last["pose"], last["shadow"]
        event = dict(
            format=LIVE, experimental=True, pin=PIN, method=METHOD, acceptedCount=len(photos),
            knowledge=pose["knowledge"], state="no_pose", reason=pose.get("reason"),
            position=None, target=None, move=None,
            photos=[p["view"] and dict(az=round(p["view"]["az"], 1), el=round(p["view"]["el"], 1))
                    for p in photos],
        )  # fmt: skip
        if last["view"] is None:
            return event
        event["position"] = {k: pose[k] for k in ("az", "el", "distance", "unit")}
        if answer["status"] != "observed":
            return event | dict(state="no_advice", reason=answer["status"])
        target = answer["options"][METHOD]
        now = frames.Station(pose["az"], pose["el"], pose["distance"], pose["unit"], 0)
        return event | dict(
            state="advice",
            target=dict(az=target["az"], el=target["el"], gain=round(target["score"], 4)),
            move=frames.move(now, target["az"], target["el"]),
        )

    def forget(self, sessions) -> None:
        """Drop the records of captures that the restaurant deleted."""
        known = {sha256(sid.encode()).hexdigest() for sid in sessions}
        for folder in ("sessions", "live"):
            for path in (self.out / folder).glob("*.json"):
                if len(path.stem) == 64 and path.stem not in known:
                    path.unlink(missing_ok=True)
        self.done = {sid: s for sid, s in self.done.items() if sid in sessions}
        used = {d for digests in sessions.values() for d in digests}
        self.marks = {d: m for d, m in self.marks.items() if d in used}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--database", type=Path, default=poses.ROOT / ".local/product/product.sqlite"
    )
    parser.add_argument("--out", type=Path, help="default: the folder e06 beside the database")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    if os.getenv("MENUAR_E06") != "1":
        raise SystemExit("Off. Set MENUAR_E06=1 to run this experiment.")
    watcher = Observer(args.database, args.out or args.database.parent / "e06")
    while True:
        try:
            if count := watcher.poll():
                print("captures updated:", count, flush=True)
        except sqlite3.OperationalError as error:  # busy or not created yet: look again
            print("database:", error, flush=True)
        if args.once:
            return
        time.sleep(0.5)


if __name__ == "__main__":
    main()
