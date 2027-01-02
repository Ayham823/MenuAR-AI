"""One record per product build: what went in, what was decided and what was measured.

Restaurant photos are private. Their records say so and can never be selected for training,
validation or testing. Data for those purposes comes only from sources whose own record names a
licence that permits it, and one source clip or dish belongs to exactly one purpose.
"""

import json
import logging
from hashlib import sha256

from backend.atomic import write_json

FORMAT = "menuar.product-record.v1"
PRIVATE, SYNTHETIC, LICENSED = "private_restaurant", "synthetic_fixture", "licensed_real"
CLASSES = (PRIVATE, SYNTHETIC, LICENSED)
PURPOSES = ("training", "validation", "testing")
logger = logging.getLogger(__name__)


def assign(record, purpose):
    """Bind a record to one purpose. Raises ValueError where that is not allowed."""
    if purpose not in PURPOSES:
        raise ValueError("Unknown purpose")
    if record.get("dataClass") not in (SYNTHETIC, LICENSED):
        raise ValueError("Private restaurant data cannot be used for " + purpose)
    if not record.get("group"):
        raise ValueError("A record needs the clip or dish that it comes from")
    if record["dataClass"] == LICENSED:
        terms = record.get("license") or {}
        if not terms.get("name") or purpose not in terms.get("permits", ()):
            raise ValueError("The licence does not permit " + purpose)
    if record["dataClass"] == SYNTHETIC and purpose == "testing":
        raise ValueError("Synthetic pictures cannot test results on real food")
    if record.get("purpose") not in (None, purpose):
        raise ValueError("The record already has another purpose")
    return record | dict(purpose=purpose)


def leaks(records):
    """Groups that appear in more than one purpose. Views of one dish must stay together."""
    seen = {}
    for record in records:
        if record.get("purpose"):
            seen.setdefault(record["group"], set()).add(record["purpose"])
    return sorted(group for group, purposes in seen.items() if len(purposes) > 1)


def build(db, folder, level, state, sid, job, images, trial, check, measured):
    decisions = [
        json.loads(row[0])
        for row in db.execute(
            "SELECT record FROM product_decisions WHERE sid=? ORDER BY pos", (sid,)
        )
    ]
    views = [
        json.loads(row[0])
        for row in db.execute("SELECT photo FROM product_events WHERE sid=? ORDER BY pos", (sid,))
    ]
    from backend.product_evidence import accepted

    engine = folder / level
    masks = sorted((engine / "masks").glob("*.png"))
    trace = engine / "output" / "trace.npz"
    return dict(
        format=FORMAT,
        dataClass=PRIVATE,
        purpose=None,
        license=None,
        group=job["dishId"],
        restaurantId=state["restaurant"]["id"],
        dishId=job["dishId"],
        sessionId=sid,
        jobId=job["id"],
        attempt=job["attempt"],
        engine=level,
        engineCommit=trial["commit"],
        engineOptions=trial.get("options"),
        images=images,
        views=views,
        acceptedViews=accepted(db, sid),
        rejectedViews=[dict(id=v["id"], code=v["code"]) for v in views if v["code"]],
        decisions=decisions,
        masks=[dict(name=p.name, sha256=sha256(p.read_bytes()).hexdigest()) for p in masks],
        cameraPoses=dict(file="output/trace.npz", sha256=sha256(trace.read_bytes()).hexdigest())
        if trace.is_file()
        else None,
        # The engines build once from all photos, so there is no state before and after a view.
        reconstructionStates=None,
        result=job["status"],
        failure=job["error"],
        geometry=check,
        diagnostics=measured,
        modelId=job["modelId"],
        createdAt=job["finishedAt"],
    )


def write(db, folder, *rest):
    """A record that cannot be written is reported and leaves the finished job as it is."""
    try:
        write_json(folder / "record.json", build(db, folder, *rest))
    except Exception:
        logger.exception("No product record for %s", folder.name)
