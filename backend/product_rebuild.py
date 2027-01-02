"""Local operator: python -m backend.product_rebuild EMAIL DISH_ID JPEG_FOLDER."""

import argparse
import base64
import gzip
import json
import logging
import os
import shutil
import subprocess
import sys
from contextlib import closing
from hashlib import sha256
from pathlib import Path

from backend import product_log, product_records, product_size
from backend.atomic import read_json, write_json
from backend.playground import (
    VERSIONS,
    cancelled,
    materialize,
    prepare,
    run_engine,
    run_measured,
)
from backend.product_engines import (
    CHECKER,
    DEFAULT,
    ENGINES,
    PRODUCT,
    TRIAL_CHECKER,
    diagnostics,
    unverified,
    verification,
)
from backend.product_server import API, ROOT, find, now, save, uid
from backend.product_store import connect

CHECK_SECONDS = 300
logger = logging.getLogger(__name__)
STAGES = ("prepare", "align", "shape", "texture", "verify", "package")
LINKING = {
    "insufficient_linked_views",
    "no_registered_model",
    "no_food_points",
    "insufficient_table_points",
    "insufficient_camera_registration",
}


class Interrupted(Exception):
    """The server is stopping. The job can be started again."""


class Progress:
    """The job record while a build runs. Stages come from the engine and are never guessed."""

    def __init__(self, db, email, jid, stopping=lambda: False):
        self.db, self.email, self.jid, self.stopping = db, email, jid, stopping
        self.marker = None
        self.stage = "prepare"

    def state(self):
        row = self.db.execute("SELECT data FROM owners WHERE email=?", (self.email,)).fetchone()
        return json.loads(row[0]) if row else None

    def job(self, state):
        return state and next((j for j in state["jobs"] if j["id"] == self.jid), None)

    def known(self):
        return self.job(self.state()) is not None

    def change(self, allowed, **values):
        """Update the job in one transaction, only from an allowed state."""
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            state = self.state()
            job = self.job(state)
            if job is None or job["status"] not in allowed:
                return False
            job.update(values)
            save(self.db, state)
            return True

    def begin(self):
        return self.change(("queued",), status="running", stage="prepare", startedAt=now())

    def fail(self, reason):
        error = dict(code="engine_unavailable", retryable=True, reason=reason)
        self.change(("queued", "running"), status="failed", finishedAt=now(), error=error)

    def enter(self, stage):
        if stage in STAGES and STAGES.index(stage) > STAGES.index(self.stage):
            if self.change(("running",), stage=stage):
                self.stage = stage

    def stopped(self):
        """Asked several times a second while the engine runs."""
        if self.stopping():
            return True
        job = self.job(self.state())
        if job is None or job["status"] != "running":
            return True
        if self.marker is not None:
            try:
                word = self.marker.read_text("ascii").strip()
                # The engine writes its files before the check. The product packages after it.
                if word != "package":
                    self.enter(word)
            except (OSError, UnicodeError):
                pass
        return False


def owner(db, email, dish):
    row = db.execute("SELECT data FROM owners WHERE email=?", (email,)).fetchone()
    if not row:
        raise ValueError("Unknown restaurant account")
    state = json.loads(row[0])
    find(state["dishes"], dish)
    return state


def rebuild(email, dish, photos, level=DEFAULT, root=ROOT):
    email = email.lower()
    if level not in ENGINES:
        raise ValueError("Unsupported engine")
    low, walk = PRODUCT[level]["minimumPhotos"], PRODUCT[level]["walk"]
    most = max(24, PRODUCT[level]["maximumPhotos"])
    with closing(connect(root / "product.sqlite")) as db:
        owner(db, email, dish)
        files = sorted(p for p in photos.iterdir() if p.suffix.lower() in {".jpeg", ".jpg"})
        if not low <= len(files) <= most or sum(p.stat().st_size for p in files) > 48 * 1024**2:
            raise ValueError(f"Choose {low}-{most} JPEG views within 48 MiB")
        sid, jid, mid = uid(), uid(), uid()
        folder = root / "runs" / sid
        folder.mkdir(parents=True)
        images = prepare(
            [base64.b64encode(p.read_bytes()).decode() for p in files],
            folder,
            most=most,
            side=walk["longestSide"] if walk else 1600,
        )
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
            stage="prepare",
            progress=None,
            error=None,
            modelId=None,
            createdAt=stamp,
            startedAt=stamp,
            finishedAt=None,
            diagnostics=None,
        )
        with db:
            db.execute("BEGIN IMMEDIATE")
            state = owner(db, email, dish)
            state["sessions"].insert(0, session)
            state["jobs"].insert(0, job)
            save(db, state)
        progress = Progress(db, email, jid)
        token = cancelled.set(progress.stopped)
        try:
            return finish(db, root, email, dish, sid, jid, mid, folder, level, images, progress)
        except BaseException:
            progress.fail(None)
            raise
        finally:
            cancelled.reset(token)


def verify_geometry(folder, level, trial):
    """Ask the pinned checker whether the model shows the food. A person still has to approve it."""
    home = folder / level / "checker"
    target = folder / level / "geometry-check.json"
    model = folder / level / "output" / (trial["model"] + ".glb")
    try:
        # Like an engine: an edit in the working tree never changes how a model is judged.
        hashes = materialize(CHECKER["commit"], CHECKER["sources"], home)
        trial["checked_by"] = dict(commit=CHECKER["commit"], sources=hashes)
        with (folder / level / "geometry-check.log").open("wb") as log:
            code = run_measured(
                [sys.executable, "-m", "ai.geometry_check", str(folder.resolve()), level],
                cwd=home,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=CHECK_SECONDS,
                env={**os.environ, "PYTHONPATH": "", "OMP_NUM_THREADS": "2"},
            ).returncode
        return verification(read_json(target), code, sha256(model.read_bytes()).hexdigest())
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return unverified("check_error")


def try_checker(db, root, folder, level, trial, job, progress):
    """Record what the experimental checker says. No model, job or review ever depends on it."""
    home, file = folder / level / "trial-checker", folder / level / "experimental-check.json"
    token = cancelled.set(progress.stopping)  # the job has ended, so only the server can stop this
    try:
        materialize(TRIAL_CHECKER["commit"], TRIAL_CHECKER["sources"], home)
        with (folder / level / "experimental-check.log").open("wb") as out:
            code = run_measured(
                [sys.executable, "-m", TRIAL_CHECKER["module"], str(folder.resolve()), level],
                cwd=home,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.STDOUT,
                timeout=CHECK_SECONDS,
                env={**os.environ, "PYTHONPATH": "", "OMP_NUM_THREADS": "2"},
            ).returncode
        report = read_json(file)
        status = {0: "passed", 2: "failed", 3: "unverified"}[code]
        glb = (folder / level / "output" / (trial["model"] + ".glb")).read_bytes()
        if report["status"] != status or report.get("glb_sha256") != sha256(glb).hexdigest():
            raise ValueError("The experimental report does not belong to this model")
        found = dict(status=status, reasons=report.get("reasons"), checker=report.get("checker"))
    except Exception as problem:
        logger.warning("No experimental check for %s", job["id"], exc_info=True)
        # A report that does not fit is set aside, so that nobody reads it as a result.
        if file.is_file():
            file.replace(file.with_suffix(".invalid"))
        found = dict(status="unverified", reasons=[type(problem).__name__.lower()], checker=None)
    finally:
        cancelled.reset(token)
    with db:
        db.execute("BEGIN IMMEDIATE")
        if progress.known():  # the capture may have been deleted meanwhile
            product_log.append(
                db,
                job["sessionId"],
                product_log.TRIAL_CHECK,
                jobId=job["id"],
                checkerCommit=TRIAL_CHECKER["commit"],
                decides=False,
                **found,
            )


def ran_out_of_memory(folder, level):
    try:
        with (folder / level / "log.txt").open("rb") as log:
            log.seek(max(0, log.seek(0, 2) - 8192))
            tail = log.read()
    except OSError:
        return False
    return any(sign in tail for sign in (b"MemoryError", b"bad_alloc", b"bad allocation"))


def failure(trial, check, folder, level):
    if check is not None and check["status"] == "failed":
        reason = check["reason"] or "check_failed"
        code = "photos_not_linked" if reason in LINKING else "geometry_rejected"
        return dict(code=code, retryable=True, reason=reason)
    reason = trial.get("reason")
    if reason == "engine_error" and ran_out_of_memory(folder, level):
        return dict(code="out_of_memory", retryable=True, reason="out_of_memory")
    code = "photos_not_linked" if reason in LINKING else "engine_unavailable"
    return dict(code=code, retryable=True, reason=reason)


def publish_files(root, folder, level, trial, mid):
    """Copy the model beside its final names, then rename, so a guest never gets half a file."""
    target = root / "assets"
    target.mkdir(exist_ok=True)
    assets, sums = {}, {}
    for ext in ("glb", "usdz"):
        source = folder / level / "output" / (trial["model"] + "." + ext)
        final, part = target / f"{mid}.{ext}", target / f"{mid}.{ext}.part"
        shutil.copyfile(source, part)
        sums[ext] = sha256(part.read_bytes()).hexdigest()
        os.replace(part, final)
        assets[ext + "Url"] = f"{API}/assets/{mid}.{ext}"
        assets[ext + "Bytes"] = final.stat().st_size
    pack(target / f"{mid}.glb")
    return assets, sums


def pack(glb):
    """A smaller copy for the way to the phone. Quick Look needs the USDZ file as it is."""
    raw = glb.read_bytes()
    packed = gzip.compress(raw, 6, mtime=0)
    if len(packed) < 0.95 * len(raw):
        part = glb.with_name(glb.name + ".gz.part")
        part.write_bytes(packed)
        os.replace(part, glb.with_name(glb.name + ".gz"))


def finish(db, root, email, dish, sid, jid, mid, folder, level, images, progress=None, waited=None):
    progress = progress or Progress(db, email, jid)
    progress.marker = folder / level / "stage.txt"
    trial, check = dict(commit=VERSIONS[level]), None
    run_engine(folder, level, trial, images)
    if progress.stopping():
        raise Interrupted
    built = trial["status"] == "succeeded"
    if built and not progress.stopped():
        progress.enter("verify")
        check = verify_geometry(folder, level, trial)
        if progress.stopping():
            raise Interrupted
    measured = diagnostics(trial, check, len(images), waited)
    write_json(
        folder / "receipt.json",
        dict(photos=images, engine=level, trial=trial, verification=check, diagnostics=measured),
    )
    assets = {}
    try:
        # A model that failed the check stays in the build folder as evidence and goes no further.
        if built and check is not None and check["status"] != "failed":
            progress.enter("package")
            assets, sums = publish_files(root, folder, level, trial, mid)
            card_mm = find(progress.state()["sessions"], sid).get("sizeCardMm")
            passed = check["status"] == "passed"
            output = folder / level / "output"
            size, factor = product_size.from_card(
                PRODUCT[level]["sizeCard"] if passed else None,
                card_mm,
                output,
                output / (trial["model"] + ".glb"),
            )
        with db:
            db.execute("BEGIN IMMEDIATE")
            state = progress.state()
            job = progress.job(state)
            if job is None or job["status"] != "running":
                discard(root, mid)
                return job
            job.update(finishedAt=now(), diagnostics=measured)
            if assets:
                session = find(state["sessions"], sid)
                session.update(status="completed", updatedAt=now())
                db.execute("INSERT INTO assets VALUES(?,?)", (mid, email))
                model = dict(
                    id=mid,
                    dishId=dish,
                    sessionId=sid,
                    revision=1
                    + max(
                        (m["revision"] for m in state["models"] if m["dishId"] == dish), default=0
                    ),
                    engine=level,
                    review="in_review",
                    reviewNote=None,
                    defects=[],
                    verification=check,
                    glbSha256=sums["glb"],
                    assets=dict(**assets, posterUrl=None, scale="display_only"),
                    triangles=trial["metrics"]["triangles"],
                    photoCount=len(images),
                    measurement=size,
                    displayFactor=factor,
                    provenance="reconstruction",
                    createdAt=now(),
                )
                state["models"].insert(0, model)
                job.update(status="succeeded", modelId=mid, stage="package", error=None)
            else:
                job.update(status="failed", error=failure(trial, check, folder, level))
            product_log.append(
                db,
                sid,
                product_log.BUILD,
                jobId=jid,
                modelId=job["modelId"],
                engine=level,
                engineCommit=trial["commit"],
                photoCount=len(images),
                status=job["status"],
                error=job["error"],
                verification=check and dict(status=check["status"], reasons=check["reasons"]),
                checkerCommit=(trial.get("checked_by") or {}).get("commit"),
            )
            # Before the commit: once the job shows as ended, its record exists.
            product_records.write(
                db, folder, level, state, sid, job, images, trial, check, measured
            )
            save(db, state)
    except BaseException:
        discard(root, mid)
        (folder / "record.json").unlink(missing_ok=True)
        raise
    if built and not progress.stopping():
        from backend.product_evidence import measure

        measure(db, folder, level, job)  # the result is already shown; nobody waits for this
        if TRIAL_CHECKER and not progress.stopping():
            try_checker(db, root, folder, level, trial, job, progress)
    return job


def discard(root, mid):
    for name in ("glb", "usdz", "glb.gz"):
        for end in ("", ".part"):
            (root / "assets" / f"{mid}.{name}{end}").unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email")
    parser.add_argument("dish")
    parser.add_argument("photos", type=Path)
    parser.add_argument("--level", default=DEFAULT, choices=ENGINES)
    result = rebuild(**vars(parser.parse_args()))
    print(json.dumps(result))
    raise SystemExit(0 if result and result["status"] == "succeeded" else 2)
