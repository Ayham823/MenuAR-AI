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
import re
import sqlite3
import sys
import time
from contextlib import closing
from datetime import datetime
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import contract
import frames
import perception
import poses
from bridge import PIN
from provider import PinnedRelease, Unavailable

from capture import sheet

FORMAT, LIVE, DECISION = "menuar.e06-session.v1", "menuar.e06-live.v1", "menuar.e06-decision.v1"
NAME = re.compile("[A-Za-z0-9_.:-]{1,80}")  # as in the contract
FEEDBACK = "menuar.e06-feedback.v1"
STRATEGY = "support"  # of the published ones; MENUAR_E06_STRATEGY or --strategy names another
STATUS = {
    "active": "CAPTURING", "paused": "CAPTURE_PAUSED", "cancelled": "USER_CANCELLED",
    "incomplete": "USER_FINISHED",
}  # fmt: skip
RENEWALS = 10  # new decisions for the same photos, after a pause or when one got too old


def apart(a: dict, b: dict) -> float:
    cosine = frames.direction(a["az"], a["el"]) @ frames.direction(b["az"], b["el"])
    return float(poses.np.degrees(poses.np.arccos(min(1.0, max(-1.0, cosine)))))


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


def calibration(size, camera, layout, settled) -> contract.Calibration:
    values = dict(
        sheet=sheet.VERSION, imageSize=size, fx=float(camera.K[0, 0]), fy=float(camera.K[1, 1]),
        cx=float(camera.K[0, 2]), cy=float(camera.K[1, 2]),
        distortion=[float(v) for v in camera.dist],
        lensKnowledge="measured" if settled else "estimated",
        layoutKnowledge="measured" if settled and layout.solved else "estimated",
        markerCorners={
            str(m): [[round(float(v), 2) for v in c] for c in q] for m, q in layout.corners.items()
        },
        reprojectionErrorPx=layout.rms_px,
    )  # fmt: skip
    ident = "c" + sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()[:16]
    return contract.Calibration(calibrationId=ident, createdAt=int(time.time() * 1000), **values)


def camera_pose(found: dict, place, now: int, lens) -> contract.CameraPose:
    if place is None:
        return contract.CameraPose(
            knowledge="unknown", measurementSource="none", timestamp=now, reason=found["reason"]
        )
    built = found["knowledge"] == "reconstructed"
    return contract.CameraPose(
        knowledge=found["knowledge"],
        measurementSource="reconstruction" if built else "marker",
        coordinateFrame="display_z_up" if built else "sheet_z_up_mm",
        position=tuple(float(v) for v in place.position), orientation=place.orientation,
        captureCentre=(0, 0, 0), azimuth=place.az, elevation=place.el, distance=place.distance,
        timestamp=now, calibrationId=None if built or not lens else lens.calibrationId,
        markers=found.get("markers"), reprojectionError=found.get("misfitPx"),
        uncertainty=contract.Uncertainty(angleDeg=found.get("angleSdDeg")),
    )  # fmt: skip


class Observer:
    def __init__(self, database: Path, out: Path, provider=None, strategy=None):
        self.strategy = strategy or os.getenv("MENUAR_E06_STRATEGY") or STRATEGY
        self.database, self.out = Path(database), Path(out)
        self.provider = provider or PinnedRelease(PIN)
        self.lenses: dict[str, dict] = {}  # sid -> photo count, lens and sheet when last solved
        self.marks: dict[str, tuple] = {}  # digest -> marker corners and photo size
        self.given: dict[str, list] = {}  # sid -> end of the last decision in ms, renewals
        self.done: dict[str, tuple] = {}  # sid -> digests already handled, with or without build
        self.places: dict[str, dict] = {}  # sid -> digest -> R, t, lens and photo size
        self.looks: dict[str, perception.Perception] = {}
        self.due: dict[str, tuple] = {}  # sid -> corners and sizes for a new lens
        self.told: dict[str, int] = {}  # sid -> last entry of the product log passed on
        self.blocked: dict[str, dict] = {}  # sid -> decision ID -> refused decision and reason
        self.answers: dict[str, dict] = {}  # sid -> photo digest -> decision ID, live pose
        self.reported: set[str] = set()  # jobs
        self.evidence: dict[str, tuple] = {}  # sid -> job, what its build showed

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
            builds, facts = self.builds(db), self.facts(db)
            self.feedback(db)
            self.events(db, sessions)
            for sid, digests in sessions.items():
                fact = facts.get(sid, {})
                revision, status = fact.get("revision"), fact.get("status", "active")
                refused = tuple(self.blocked.get(sid, ()))
                state = tuple(digests), builds.get(sid), refused, revision, status
                before = self.done.get(sid)
                if before == state and not self.stale(sid, status):
                    continue
                if before and before[:3] == state[:3] and status != "active":
                    self.done[sid] = state  # paused or ended: nothing new to say
                    continue
                if before and before[0] != state[0]:
                    self.given.pop(sid, None)
                for pos, digest in enumerate(digests):
                    if digest in self.marks:
                        continue
                    row = db.execute(
                        "SELECT jpeg FROM product_frames WHERE sid=? AND digest=?", (sid, digest)
                    ).fetchone()
                    if row is None or sha256(row[0]).hexdigest() != digest:
                        self.marks[digest] = ({}, (0, 0))
                        continue
                    try:
                        image = poses.gray(row[0])
                    except ValueError:  # one broken photo must not stop the observer
                        self.marks[digest] = ({}, (0, 0))
                        continue
                    self.marks[digest] = sheet.detect(image), image.shape[::-1]
                if self.handle(sid, digests, builds.get(sid), fact):
                    self.done[sid] = state
                changed += 1
        self.forget(sessions)
        return changed

    def look(self) -> bool:
        """Idle work for photos that have their answer: the lens, then food and quality of one
        photo. False when nothing is left."""
        if self.due:
            sid = next(iter(self.due))
            self.solve(sid, *self.due.pop(sid))  # for the next photo
            return True
        for sid, (digests, *_) in self.done.items():
            ident = sha256(sid.encode()).hexdigest()
            seen = self.looks.setdefault(sid, perception.Perception(ident))
            if (digest := seen.missing(digests)) is None:
                if seen.written != digests:  # a photo was deleted
                    self.note(seen, sid, digests)
                continue
            with closing(self.connect()) as db:
                row = db.execute(
                    "SELECT jpeg FROM product_frames WHERE sid=? AND digest=?", (sid, digest)
                ).fetchone()
            if row is None:  # deleted a moment ago
                continue
            places = self.places.get(sid, {})
            jpeg = row[0] if sha256(row[0]).hexdigest() == digest else b""
            seen.add(digest, jpeg, self.marks.get(digest, ({},))[0], places.get(digest))
            if seen.missing(digests) is None:
                self.note(seen, sid, digests)
            return True
        return False

    def note(self, seen, sid, digests) -> None:
        seen.measure(digests, self.places.get(sid, {}))
        write(self.out / "perception" / f"{seen.ident}.json", seen.record(digests))
        seen.written = digests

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

    def feedback(self, db) -> None:
        """Pass on what each finished build shows, refused builds too. Research may draw on it."""
        for sid, jid in db.execute(
            "SELECT json_extract(j.value,'$.sessionId'),json_extract(j.value,'$.id') "
            "FROM owners,json_each(owners.data,'$.jobs') j "
            "WHERE json_extract(j.value,'$.status') IN ('succeeded','failed') "
            "ORDER BY json_extract(j.value,'$.finishedAt')"
        ).fetchall():
            if jid in self.reported:
                continue
            # the product writes it some seconds after the build
            file = next((self.database.parent / "runs" / jid).glob("*/defects.json"), None)
            if file is None:
                continue
            try:
                found = contract.ReconstructionEvidence(**json.loads(file.read_text("utf-8")))
            except (OSError, ValueError):
                continue
            self.reported.add(jid)
            self.evidence[sid] = jid, found
            taken = self.provider.submit_reconstruction_evidence(found)
            ident = sha256(sid.encode()).hexdigest()
            write(
                self.out / "feedback" / f"{ident}.json",
                dict(
                    format=FEEDBACK, id=ident, pin=PIN, acceptedByResearch=taken,
                    reason=None if taken else "release_takes_no_feedback",
                    evidence=found.model_dump(mode="json"),
                ),
            )  # fmt: skip

    def stale(self, sid: str, status: str) -> bool:
        end, renewals = self.given.get(sid, (None, 0))
        return (
            status == "active"
            and end is not None
            and renewals < RENEWALS
            and time.time() * 1000 >= end
        )

    def events(self, db, sessions) -> None:
        """Pass on what became of each decision, in order. After a restart everything again."""
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='product_log'").fetchone():
            return
        for sid in sessions:
            rows = db.execute(
                "SELECT seq,kind,stamp,body FROM product_log WHERE sid=? AND seq>? ORDER BY seq",
                (sid, self.told.get(sid, 0)),
            ).fetchall()
            for seq, kind, stamp, text in rows:
                self.told[sid] = seq
                body = json.loads(text)
                if kind == "LIVE_MEASUREMENT" and body.get("answers"):
                    self.answers.setdefault(sid, {})[body["sha256"]] = body["answers"]
                if kind != "DECISION_EVENT" or not body["decisionId"]:
                    continue
                if not NAME.fullmatch(body["decisionId"]):
                    continue
                event = contract.DecisionEvent(
                    sessionId=sha256(sid.encode()).hexdigest(), decisionId=body["decisionId"],
                    state=body["state"], reason=body["reason"],
                    timestamp=int(datetime.fromisoformat(stamp).timestamp() * 1000),
                    captureId=body.get("captureId"), pose=body.get("pose"),
                )  # fmt: skip
                if event.state == "VALIDATED":
                    self.provider.acknowledge_decision(event)
                elif event.state in ("EXECUTED", "REJECTED", "CANCELLED", "EXPIRED"):
                    self.provider.submit_execution_result(event)
                if event.reason == "person_refused":
                    row = db.execute(
                        "SELECT body FROM product_execution WHERE did=?", (event.decisionId,)
                    ).fetchone()
                    refused = contract.Decision(**json.loads(row[0]))
                    self.blocked.setdefault(sid, {})[event.decisionId] = refused, event.reason

    def facts(self, db) -> dict[str, dict]:
        """What the product knows about each session."""
        rows = db.execute(
            "SELECT json_extract(s.value,'$.id'),json_extract(s.value,'$.stateRevision'),"
            "json_extract(s.value,'$.acceptedCount'),json_extract(s.value,'$.status'),"
            "json_extract(s.value,'$.rejectedCount'),json_extract(s.value,'$.plannedCount'),"
            "json_extract(s.value,'$.createdAt') "
            "FROM owners,json_each(owners.data,'$.sessions') s"
        )
        return {
            sid: dict(
                revision=count if n is None else n, status=status, rejected=rejected or 0,
                planned=planned, created=created,
            )
            for sid, n, count, status, rejected, planned, created in rows
        }  # fmt: skip

    def place(self, sid: str, found: dict, sizes: dict) -> dict[str, dict]:
        """Positions of all photos. Lens and sheet are solved again only now and then."""
        size = list(sizes.values())[-1]
        before = self.lenses.get(sid)
        # a flat sheet is solved in a moment, so it is solved anew for every photo
        bent = before and before["known"][1].solved
        if bent and before["size"] == size and len(set(sizes.values())) == 1:
            count, settled = before["count"], before["known"][2]
            if count <= len(found) < (1.5 * count if settled else count + 4):
                return poses.bent(found, size, None, None, before["known"])
        alike = before and before["size"] == size and len(set(sizes.values())) == 1
        if alike and len(found) >= poses.FULL_LENS:
            return self.solve(sid, found, sizes, before["known"])
        return self.solve(sid, found, sizes)

    def solve(self, sid: str, found: dict, sizes: dict, known=None) -> dict[str, dict]:
        size, lenses = list(sizes.values())[-1], {}
        placed = poses.solve(found, sizes, lenses, known)
        if size in lenses:
            self.lenses[sid] = dict(size=size, count=len(found), known=lenses[size])
            self.lenses[sid]["calibration"] = calibration(size, *lenses[size])
        elif known:  # answered with the lens known so far; the new one is solved when idle
            self.due[sid] = found, sizes
        else:
            self.lenses.pop(sid, None)
        return placed

    def handle(self, sid: str, digests: list[str], trace: Path | None, fact=None) -> bool:
        ident = sha256(sid.encode()).hexdigest()
        names = [str(i) for i in range(len(digests))]
        placed = self.place(
            sid,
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
        photos, now = [], int(time.time() * 1000)
        for n, digest in zip(names, digests, strict=True):
            found = dict(placed[n])
            place = found.pop("station", None)
            photo = dict(id=n, digest=digest, pose=found, view=place and place.view(n))
            if place:
                photo["pose"] |= dict(
                    az=round(place.az, 2), el=round(place.el, 2), distance=round(place.distance, 3),
                    unit=place.unit, offAxisDeg=round(place.off_axis, 1),
                )  # fmt: skip
            # advice that was given stays as it was, although later photos sharpen the poses
            photo["shadow"] = kept.get(n) or dict(status="not_asked")
            photo["contract"] = camera_pose(found, place, now, self.calibration(sid))
            photos.append(photo)
        self.keep(sid, digests, placed)
        seen = self.looks.get(sid)
        shown = self.evidence.get(sid, (None, None))[1]
        answer, ok = self.decide(sid, photos, fact or {}, now, seen, shown)
        fresh, old = answer.pop("shadow"), photos[-1]["shadow"]
        if old["status"] == "observed" and answer["decision"]:
            fresh["before"] = [*old.pop("before", []), old]  # what was given is never lost
        if old["status"] != "observed" or answer["decision"]:
            photos[-1]["shadow"] = fresh
        if answer["decision"]:
            renewals = self.given[sid][1] + 1 if sid in self.given else 0
            self.given[sid] = [answer["decision"]["validUntil"], renewals]
        for photo in photos:
            del photo["contract"]
        for before, after in zip(photos, photos[1:], strict=False):
            if before["shadow"]["status"] == "observed" and after["view"]:
                before["shadow"]["nextPhotoApartDeg"] = {
                    m: round(apart(o, after["view"]), 1)
                    for m, o in before["shadow"]["options"].items()
                }
        live = self.live(photos, answer["decision"])
        if live["knowledge"] == "reconstructed":  # known only now, so it guided nobody
            live |= dict(state="after_build", target=None, move=None)
        write(path, dict(format=FORMAT, id=ident, pin=PIN, method=self.strategy, photos=photos))
        write(self.out / "decisions" / f"{ident}.json", answer)
        write(self.out / "live" / f"{ident}.json", live)
        return ok

    def calibration(self, sid):
        return self.lenses.get(sid, {}).get("calibration")

    def keep(self, sid, digests, placed) -> None:
        """Places and lens for the examination of the photos, as they are known now."""
        known = self.lenses.get(sid, {}).get("known")
        self.places[sid] = {
            d: (
                poses.np.array(p["station"].orientation),
                -poses.np.array(p["station"].orientation) @ poses.np.array(p["station"].position),
                known[0].K, known[0].dist, self.marks[d][1],
            )
            for d, p in zip(digests, (placed[str(i)] for i in range(len(digests))), strict=True)
            if known and p.get("station") and p["knowledge"] in ("measured", "estimated")
            and self.marks[d][1] == self.lenses[sid]["size"]
        }  # fmt: skip

    def decide(self, sid, photos, fact, now, looked=None, shown=None) -> tuple[dict, bool]:
        """Research's answer for the photos as they are now. False: worth asking again soon."""
        ident, lens, revision = (
            sha256(sid.encode()).hexdigest(), self.calibration(sid), fact.get("revision"),
        )  # fmt: skip
        answer = dict(
            format=DECISION, decision=None, unavailable=None, calibration=None, capabilities=None
        )
        if lens:
            answer["calibration"] = lens.model_dump(mode="json")
        last = photos[-1]["contract"]
        if last.knowledge not in ("measured", "estimated"):
            reason = last.reason or "no_live_position"  # cameras of a finished build guide nobody
            return answer | dict(unavailable=reason, shadow=dict(status="no_pose")), True
        captures = [
            contract.Capture(
                captureId=f"p{p['id']}",
                sha256=p["digest"],
                pose=p["contract"],
                decisionId=self.answers.get(sid, {}).get(p["digest"], {}).get("decisionId"),
            )  # fmt: skip
            for p in photos
        ]
        digest = contract.captures_sha256(p["digest"] for p in photos)
        number = len(photos) if revision is None else revision
        seen = contract.Observation(
            sessionId=ident, observationId=f"o{number}-{digest[:12]}", stateRevision=number,
            capturesSha256=digest, timestamp=now, cameraPose=last, calibration=lens,
            acceptedCaptures=captures,
            physicalConstraints=perception.constraints(
                now, looked and looked.limits,
                {} if fact.get("planned") is None else dict(maximumPhotos=fact["planned"]),
            ),
            **(looked.newest([p["digest"] for p in photos]) if looked else {}),
            partialGeometry=looked and looked.geometry(),
            reconstructionEvidence=shown,
            operationalStatus=contract.OperationalStatus(
                status=STATUS.get(fact.get("status", "active"), "USER_FINISHED"),
                mode="RESEARCH_EXPERIMENTAL", tracking="MARKER_BASED",
                acceptedCount=len(photos), rejectedCount=fact.get("rejected", 0),
                elapsedMs=max(0, now - int(datetime.fromisoformat(fact["created"]).timestamp() * 1000))
                if fact.get("created") else None,
            ),
        )  # fmt: skip
        try:
            started = time.perf_counter()
            self.provider.submit_observation(seen)
            offers = self.provider.capabilities()
            if self.strategy not in offers.strategies:
                raise Unavailable("strategy_not_published")
            chosen = {}
            for m in offers.strategies:
                chosen[m] = self.provider.request_decision(ident, m)
                for refused, reason in self.blocked.get(sid, {}).values():
                    chosen[m] = self.provider.request_updated_decision(
                        ident, refused.model_copy(update=dict(strategy=m)), reason
                    )
        except Unavailable as error:
            again = str(error).startswith(("provider_", "research_"))
            return answer | dict(
                unavailable=str(error), shadow=dict(status="unavailable", reason=str(error))
            ), not again
        finally:
            self.provider.close_session(ident)
        shadow = dict(
            status="observed",
            decisionId=chosen[self.strategy].decisionId,
            stateRevision=number,
            options={
                m: dict(az=d.targetPose.azimuth, el=d.targetPose.elevation, score=d.score)
                for m, d in chosen.items()
                if d.targetPose
            },
            milliseconds=round(1000 * (time.perf_counter() - started), 1),
        )
        return answer | dict(
            decision=chosen[self.strategy].model_dump(mode="json"), shadow=shadow,
            capabilities=offers.model_dump(mode="json"),
        ), True  # fmt: skip

    def live(self, photos: list[dict], decision: dict | None) -> dict:
        """Experimental advice for the next photo. Without a measured pose there is none."""
        last = photos[-1]
        pose, answer = last["pose"], last["shadow"]
        event = dict(
            format=LIVE, experimental=True, pin=PIN, method=self.strategy, acceptedCount=len(photos),
            knowledge=pose["knowledge"], state="no_pose", reason=pose.get("reason"),
            position=None, target=None, move=None,
            photos=[p["view"] and dict(az=round(p["view"]["az"], 1), el=round(p["view"]["el"], 1))
                    for p in photos],
        )  # fmt: skip
        if last["view"] is None:
            return event
        event["position"] = {k: pose[k] for k in ("az", "el", "distance", "unit")}
        if decision is None:
            reason = answer.get("reason") or answer["status"]
            return event | dict(state="no_advice", reason=reason)
        target = decision["targetPose"]
        if target is None:
            return event | dict(state="stop", reason=decision["stoppingReason"])
        now = frames.Station(pose["az"], pose["el"], pose["distance"], pose["unit"], 0)
        return event | dict(
            state="advice",
            target=dict(
                az=target["azimuth"], el=target["elevation"], gain=round(decision["score"], 4)
            ),
            move=frames.move(now, target["azimuth"], target["elevation"]),
        )

    def forget(self, sessions) -> None:
        """Drop the records of captures that the restaurant deleted."""
        known = {sha256(sid.encode()).hexdigest() for sid in sessions}
        for folder in ("sessions", "live", "decisions", "perception", "feedback"):
            for path in (self.out / folder).glob("*.json"):
                if len(path.stem) == 64 and path.stem not in known:
                    path.unlink(missing_ok=True)
        self.done = {sid: s for sid, s in self.done.items() if sid in sessions}
        self.given = {sid: v for sid, v in self.given.items() if sid in sessions}
        self.lenses = {sid: v for sid, v in self.lenses.items() if sid in sessions}
        self.places = {sid: v for sid, v in self.places.items() if sid in sessions}
        self.due = {sid: v for sid, v in self.due.items() if sid in sessions}
        self.told = {sid: v for sid, v in self.told.items() if sid in sessions}
        self.blocked = {sid: v for sid, v in self.blocked.items() if sid in sessions}
        self.answers = {sid: v for sid, v in self.answers.items() if sid in sessions}
        self.evidence = {sid: v for sid, v in self.evidence.items() if sid in sessions}
        self.looks = {sid: v for sid, v in self.looks.items() if sid in sessions}
        used = {d for digests in sessions.values() for d in digests}
        self.marks = {d: m for d, m in self.marks.items() if d in used}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--database", type=Path, default=poses.ROOT / ".local/product/product.sqlite"
    )
    parser.add_argument("--out", type=Path, help="default: the folder e06 beside the database")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--strategy", help="mad, support or shape; default: support")
    args = parser.parse_args()
    if os.getenv("MENUAR_E06") != "1":
        raise SystemExit("Off. Set MENUAR_E06=1 to run this experiment.")
    watcher = Observer(args.database, args.out or args.database.parent / "e06", None, args.strategy)
    while True:
        try:
            if count := watcher.poll():
                print("captures updated:", count, flush=True)
            elif watcher.look():
                continue  # the next photo at once, unless a new one came in
        except sqlite3.OperationalError as error:  # busy or not created yet: look again
            print("database:", error, flush=True)
        if args.once:
            return
        time.sleep(0.5)


if __name__ == "__main__":
    main()
