"""Local operator: python -m backend.product_rebuild EMAIL DISH_ID JPEG_FOLDER."""

import argparse
import base64
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from backend.playground import VERSIONS, prepare, run_engine
from backend.product_server import API, ROOT, find, now, save, uid


def owner(db, email, dish):
    row = db.execute("SELECT data FROM owners WHERE email=?", (email,)).fetchone()
    if not row:
        raise ValueError("Unknown restaurant account")
    state = json.loads(row[0])
    find(state["dishes"], dish)
    return state


def rebuild(email, dish, photos, level="outline-hull-v1", root=ROOT):
    email = email.lower()
    if level not in ("outline-hull-v1", "colmap-surface-v2", "plate-orbit-v1"):
        raise ValueError("Unsupported engine")
    with closing(sqlite3.connect(root / "product.sqlite")) as db:
        owner(db, email, dish)
        files = sorted(p for p in photos.iterdir() if p.suffix.lower() in {".jpeg", ".jpg"})
        if not 4 <= len(files) <= 24 or sum(p.stat().st_size for p in files) > 48 * 1024**2:
            raise ValueError("Choose 4-24 JPEG views within 48 MiB")
        sid, jid, mid = uid(), uid(), uid()
        folder = root / "runs" / sid
        folder.mkdir(parents=True)
        images = prepare([base64.b64encode(p.read_bytes()).decode() for p in files], folder)
        stamp = now()
        session = dict(
            id=sid,
            dishId=dish,
            status="completed",
            acceptedCount=len(images),
            rejectedCount=0,
            plannedCount=len(images),
            scenario="local-import",
            createdAt=stamp,
            updatedAt=stamp,
            jobId=jid,
        )
        job = dict(
            id=jid,
            dishId=dish,
            sessionId=sid,
            attempt=1,
            status="running",
            stage="align",
            progress=0,
            error=None,
            modelId=None,
            createdAt=stamp,
            finishedAt=None,
        )
        with db:
            db.execute("BEGIN IMMEDIATE")
            state = owner(db, email, dish)
            state["sessions"].insert(0, session)
            state["jobs"].insert(0, job)
            save(db, state)
        return finish(db, root, email, dish, sid, jid, mid, folder, level, images)


def finish(db, root, email, dish, sid, jid, mid, folder, level, images):
    trial = dict(commit=VERSIONS[level])
    run_engine(folder, level, trial, images)
    (folder / "receipt.json").write_text(
        json.dumps(dict(photos=images, engine=level, trial=trial)), encoding="utf8"
    )
    with db:
        db.execute("BEGIN IMMEDIATE")
        state = owner(db, email, dish)
        job = find(state["jobs"], jid)
        if job["status"] == "cancelled":
            return job
        assets = {}
        if trial["status"] == "succeeded":
            (root / "assets").mkdir(exist_ok=True)
            for ext in ("glb", "usdz"):
                name = mid + "." + ext
                source = folder / level / "output" / (trial["model"] + "." + ext)
                with (root / "assets" / name).open("xb") as output:
                    output.write(source.read_bytes())
                assets[ext + "Url"] = API + "/assets/" + name
                assets[ext + "Bytes"] = source.stat().st_size
        job.update(finishedAt=now(), status=trial["status"])
        if assets:
            find(state["sessions"], sid).update(status="completed", updatedAt=now())
            db.execute("INSERT INTO assets VALUES(?,?)", (mid, email))
            revision = 1 + sum(m["dishId"] == dish for m in state["models"])
            model = dict(
                id=mid,
                dishId=dish,
                sessionId=sid,
                revision=revision,
                engine=level,
                review="in_review",
                reviewNote=None,
                assets=dict(**assets, posterUrl=None, scale="display_only"),
                triangles=trial["metrics"]["triangles"],
                photoCount=len(images),
                measurement=dict(
                    status="needs_calibration",
                    dimensionsM=dict(value=None, knowledge="unknown"),
                    reference=None,
                ),
                provenance="reconstruction",
                createdAt=now(),
            )
            state["models"].insert(0, model)
            job.update(modelId=mid, stage="package", progress=1)
        else:
            reason = trial.get("reason")
            code = (
                "photos_not_linked"
                if reason in ("insufficient_linked_views", "no_registered_model", "no_food_points")
                else "engine_unavailable"
            )
            job["error"] = dict(code=code, retryable=True, reason=reason)
        save(db, state)
    return job


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email")
    parser.add_argument("dish")
    parser.add_argument("photos", type=Path)
    parser.add_argument("--level", default="outline-hull-v1")
    result = rebuild(**vars(parser.parse_args()))
    print(json.dumps(result))
    raise SystemExit(0 if result["status"] == "succeeded" else 2)
