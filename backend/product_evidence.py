"""What a build measured, in one piece, for a model that passed and for one that was refused.

It reports measurements and draws no conclusion: whether another photo would help, and from where,
is a research decision. The report of the geometry check is passed on complete and unchanged.
"""

import json
import logging
from pathlib import Path

from backend.atomic import read_json, write_json
from backend.product_engines import verification_of
from backend.product_server import check

FORMAT = "menuar.reconstruction-evidence.v1"


def optional(path):
    try:
        return read_json(path)
    except (OSError, ValueError):
        return None


def accepted(db, sid):
    """Image ids of the photos that are part of the capture, in order."""
    rows = db.execute("SELECT photo FROM product_events WHERE sid=? ORDER BY pos", (sid,))
    gone = {
        str(row[0]) for row in db.execute("SELECT pos FROM product_withdrawn WHERE sid=?", (sid,))
    }
    photos = [json.loads(row[0]) for row in rows]
    return [
        p["id"] for p in photos if p["disposition"] == "accepted" and p["viewpointId"] not in gone
    ]


def measure(db, folder, engine, job):
    """List the defects of a finished build. It decides nothing, so a failure here changes nothing."""
    try:
        from ai.model_evidence import evidence as defects

        ids = accepted(db, job["sessionId"])
        found = defects(folder, engine, job["modelId"] or job["id"])
        # The engines name their photos 00.jpg, 01.jpg ... in capture order.
        found["sourceCaptureIds"] = [ids[int(Path(n).stem)] for n in found["sourceCaptureIds"]]
        write_json(folder / engine / "defects.json", found)
    except Exception:
        logging.getLogger(__name__).warning("No defect list for %s", job["id"], exc_info=True)


def evidence(db, root, state, job):
    check(job["status"] in ("succeeded", "failed"), 409, "build_not_finished")
    folder = root / "runs" / job["id"]
    receipt = optional(folder / "receipt.json")
    check(receipt, 404, "no_evidence")
    model = next((m for m in state["models"] if m["id"] == job["modelId"]), None)
    trial, engine = receipt["trial"], receipt["engine"]
    tried = optional(folder / engine / "experimental-check.json")
    verdict = verification_of(dict(verification=receipt["verification"]))
    return dict(
        format=FORMAT,
        sessionId=job["sessionId"],
        jobId=job["id"],
        attempt=job["attempt"],
        modelId=job["modelId"],
        modelRevision=model and model["revision"],
        engineVersion=engine,
        engineCommit=trial.get("commit"),
        checkerCommit=(trial.get("checked_by") or {}).get("commit"),
        # Its cameras were computed from the photos after the capture, never tracked live.
        poseSource="RECONSTRUCTED_POSE",
        verificationStatus=verdict["status"],
        reasons=verdict["reasons"],
        warnings=verdict["warnings"],
        geometryCheck=optional(folder / engine / "geometry-check.json"),
        # Recorded beside the check above for comparison. It never changes a status.
        experimentalCheck=tried and dict(decides=False, report=tried),
        # ReconstructionEvidence of the E06 contract. It follows some seconds after the build.
        defects=optional(folder / engine / "defects.json"),
        # Photos that were added after this build are not part of it.
        sourceCaptureIds=accepted(db, job["sessionId"])[: len(receipt["photos"])],
        buildError=job["error"],
        createdAt=job["finishedAt"],
    )
