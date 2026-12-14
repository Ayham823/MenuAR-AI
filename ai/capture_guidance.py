"""Registration-first capture guidance over calibrated P03 revisions."""

from statistics import median

MAX_ATTEMPTS = 8
MAX_REVIEW_GAIN = 0.05
MIN_REVIEW_SUPPORT = 0.30
MAX_REVIEW_ERROR_PX = 1.0


def evidence(increment):
    points = len(increment.cloud.tracks)
    errors = [error for track in increment.cloud.tracks for error in track.point.reprojection_px]
    return {
        "sparse_points": points,
        "new_track_fraction": increment.new_tracks / points if points else 0,
        "extended_track_fraction": increment.extended_tracks / points if points else 0,
        "reprojection_median_px": median(errors) if errors else None,
    }


def decide(candidates, history, attempts):
    """Return a bounded recommendation, keeping unseen coverage and scale unknown."""
    current = history[-1]
    if attempts >= MAX_ATTEMPTS:
        return {
            "status": "capture_cap",
            "reason": "Capture budget reached. Review remaining gaps.",
            "candidate": None,
            "evidence": current,
        }
    low_gain = len(history) >= 3 and all(
        row["new_track_fraction"] <= MAX_REVIEW_GAIN
        and row["extended_track_fraction"] >= MIN_REVIEW_SUPPORT
        and row["reprojection_median_px"] is not None
        and row["reprojection_median_px"] <= MAX_REVIEW_ERROR_PX
        for row in history[-2:]
    )
    if low_gain:
        return {
            "status": "review",
            "reason": "Two registered views added little sparse support. Review quality before more capture.",
            "candidate": None,
            "evidence": current,
        }
    nearby = [
        row
        for row in candidates
        if row["heuristic_score"] is not None
        and row["candidate"]["identifier"] in ("-18deg", "+18deg")
    ]
    if not nearby:
        return {
            "status": "bridge_required",
            "reason": "The nearby candidate poses lack projected support. Take a small bridge step.",
            "candidate": None,
            "evidence": current,
        }
    best = max(nearby, key=lambda row: (row["visible_support"], row["heuristic_score"]))
    return {
        "status": "next_view",
        "candidate": best["candidate"]["identifier"],
        "reason": "This small orbit step retains the most projected support among nearby candidates.",
        "projected_support": best["visible_support"],
        "evidence": current,
    }
