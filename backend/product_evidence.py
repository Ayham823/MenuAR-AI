"""What a build measured, in one piece, for a model that passed and for one that was refused.

It reports measurements and draws no conclusion: whether another photo would help, and from where,
is a research decision. The report of the geometry check is passed on complete and unchanged.
"""

import json

from backend.atomic import read_json
from backend.product_engines import verification_of
from backend.product_server import check

FORMAT = "menuar.reconstruction-evidence.v1"


def optional(path):
    try:
        return read_json(path)
    except (OSError, ValueError):
        return None


def evidence(db, root, state, job):
    check(job["status"] in ("succeeded", "failed"), 409, "build_not_finished")
    folder = root / "runs" / job["id"]
    receipt = optional(folder / "receipt.json")
    check(receipt, 404, "no_evidence")
    model = next((m for m in state["models"] if m["id"] == job["modelId"]), None)
    trial, engine = receipt["trial"], receipt["engine"]
    photos = [
        json.loads(row[0])
        for row in db.execute(
            "SELECT photo FROM product_events WHERE sid=? ORDER BY pos", (job["sessionId"],)
        )
    ]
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
        # Places of defects, once the reconstruction side writes them. Unknown until then.
        defects=optional(folder / engine / "defects.json"),
        sourceCaptureIds=[p["id"] for p in photos if p["disposition"] == "accepted"],
        buildError=job["error"],
        createdAt=job["finishedAt"],
    )
