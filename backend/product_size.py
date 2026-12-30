"""Real size of a model: estimated from a printed card, verified only by a person with a ruler."""

import logging
from hashlib import sha256
from math import isfinite

logger = logging.getLogger(__name__)
CARD_MM = (40, 60)
LENGTH_M = (0.01, 1.0)
# A product rule: the ruler and the card have to agree this closely. It is no accuracy claim.
AGREE = 0.05
REASONS = {
    "marker_not_seen_enough": "size_card_not_seen",
    "marker_seen_from_one_side": "size_card_unclear",
    "marker_does_not_fit": "size_card_unclear",
}


def unknown(reason=None):
    size = dict(value=None, knowledge="unknown") | (dict(reason=reason) if reason else {})
    return dict(
        status="needs_calibration", dimensionsM=size, reference=None, spread=None, ruler=None
    )


def from_card(card, side_mm, output, glb):
    """What the photos say about the size. A failure here never costs the model."""
    if not card:
        return unknown()
    if side_mm is None:
        return unknown("no_size_card")
    try:
        from ai.real_size import measure_run

        found = measure_run(output, glb, side_mm, card["markerId"])
        size = found.get("dimensions_m")
        if found["status"] != "estimated" or not all(isfinite(v) and v > 0 for v in size):
            return unknown(REASONS.get(found.get("reason"), "size_card_unclear"))
        return unknown() | dict(
            status="estimated",
            dimensionsM=dict(value=size, knowledge="estimated"),
            spread=found["spread"],
        )
    except Exception:
        logger.exception("No size for %s", sha256(str(glb).encode()).hexdigest()[:12])
        return unknown("size_card_unclear")


def confirm(measurement, length_m, side_mm):
    """Compare the card's length with a ruler. Only close agreement makes a size verified."""
    size = measurement["dimensionsM"]["value"]
    off = abs(size[0] - length_m) / length_m
    agrees = off <= AGREE
    seen = dict(value=size, knowledge="measured" if agrees else "estimated")
    return measurement | dict(
        status="verified" if agrees else "estimated",
        dimensionsM=seen if agrees else seen | dict(reason="size_card_disagrees"),
        reference=f"Printed {side_mm:g} mm card, length checked with a ruler" if agrees else None,
        ruler=dict(lengthM=length_m, difference=round(off, 4)),
    )
