"""Adaptive capture: print a run's next-photo plan, or replay the loop on a recorded sweep.

    uv run --locked --no-sync python -m scripts.adaptive_capture plan <run.json>
    uv run --locked --no-sync python -m scripts.adaptive_capture replay <frames-folder> \
        <reference-summary.json> <new-output-folder> --start f054,f058,... [--rounds 3] \
        [--level colmap-sparse-v2-foodmask] [--baseline random --seed 1]

``replay`` drives the real local generation (``backend.level_generation.Generation``): it
generates the start photos, reads the plan (``backend.capture_plan``), "takes" each planned shot
by picking the recorded frame nearest that position, adds those photos to the same session
(lineage ``added``) and generates again, for a number of rounds. A frame is accepted only if it
lies within ``capture_plan.FILLED`` degrees of the shot; shots the recording cannot provide (for example a
lower ring, when the camera never moved down) are listed as unavailable, never invented.

Frame positions come from a reference reconstruction of every frame (``scripts.engines sfm`` on
the whole folder). It is only used to decide which recorded frame a person standing at the shot
would have taken; every scored number comes from the new runs. ``--baseline random`` adds the
same number of photos per round chosen at random from unused frames, for comparison.
"""

import argparse
import base64
import json
import random
import sys
import time
from hashlib import sha256
from pathlib import Path

from backend import capture_plan
from backend.capture_plan import (
    _align,
    _diff,
    _wrap,
    geometry,
    ground_plane,
    plan,
    progress,
)

HEIGHT_MATCH = 12.0  # a recorded frame counts as the shot only at about the same height


def _reference(path: Path) -> dict:
    summary = json.loads(path.read_text("utf-8"))
    model = max(summary["models"], key=lambda m: (m["registered"], m["points"]))
    names = sorted(camera["name"] for camera in model["cameras"])
    if "ground" not in model:  # summaries written before the engine saved the table plane
        import pycolmap

        sparse = pycolmap.Reconstruction(str(path.parent / "sparse" / str(model["id"])))
        model["ground"] = ground_plane(
            [point.xyz for point in sparse.points3D.values()],
            [camera["center"] for camera in model["cameras"]],
        )
    found = geometry({"photos": [{"name": n} for n in names], "metrics": model})
    if found is None:
        raise SystemExit("The reference reconstruction has no usable camera poses.")
    return {
        "names": names,
        "geometry": found,
        "azimuth": {names[p["index"]]: p["azimuth"] for p in found["photos"]},
        "elevation": {names[p["index"]]: p["elevation"] for p in found["photos"]},
    }


def _wait(store, run_id) -> dict:
    while True:
        receipt = store.read(run_id)
        if receipt and receipt["status"] != "processing":
            return receipt
        time.sleep(1)


def _encode(folder: Path, names: list[str]) -> list[str]:
    return [base64.b64encode((folder / name).read_bytes()).decode("ascii") for name in names]


def _take(shots, receipt, session, reference, used) -> tuple[list[str], list[dict]]:
    """The recorded frame a person standing at each planned shot would have taken."""
    found = plan(receipt)["geometry"]
    taken, notes = [], []
    if found is None:
        return taken, [{"label": s["label"], "result": "no_geometry"} for s in shots]
    # Map this run's azimuths into the reference frame through the photos both contain.
    mapped = {
        "photos": [
            {"index": photo["index"], "azimuth": reference["azimuth"][session[photo["index"]]]}
            for photo in found["photos"]
            if session[photo["index"]] in reference["azimuth"]
        ]
    }
    fit = _align(found, mapped)
    # Elevations are compared through the photos both contain, like the azimuths.
    lifts = [
        reference["elevation"][session[photo["index"]]] - photo["elevation"]
        for photo in found["photos"]
        if session[photo["index"]] in reference["elevation"]
    ]
    lift = sorted(lifts)[len(lifts) // 2] if lifts else 0.0
    for shot in shots:
        if "azimuth" not in shot:
            notes.append({"label": shot["label"], "kind": shot["kind"], "result": "retake_only"})
            continue
        if fit is None:
            notes.append({"label": shot["label"], "kind": shot["kind"], "result": "no_alignment"})
            continue
        target = _wrap(fit[0] * shot["azimuth"] + fit[1])
        candidates = [
            name
            for name in reference["names"]
            if name not in used
            and abs(_diff(reference["azimuth"][name], target)) <= capture_plan.FILLED
            and abs(reference["elevation"][name] - (shot["elevation"] + lift)) <= HEIGHT_MATCH
        ]
        if not candidates:
            notes.append(
                {
                    "label": shot["label"],
                    "kind": shot["kind"],
                    "target": round(target, 1),
                    "result": "not_in_recording",
                }
            )
            continue
        name = min(candidates, key=lambda n: abs(_diff(reference["azimuth"][n], target)))
        used.add(name)
        taken.append(name)
        notes.append(
            {
                "label": shot["label"],
                "kind": shot["kind"],
                "target": round(target, 1),
                "frame": name,
                "frame_azimuth": reference["azimuth"][name],
                "result": "taken",
            }
        )
    return taken, notes


def _row(receipt: dict, found: dict) -> dict:
    metrics = receipt.get("metrics") or {}
    return {
        "run": receipt["id"],
        "status": receipt["status"],
        "reason": receipt.get("reason"),
        "photos": len(receipt["photos"]),
        "linked": found["linked"],
        "distinct": found["distinct"],
        "span_degrees": found["span_degrees"],
        "largest_gap_degrees": found["largest_gap_degrees"],
        "elevation_spread_degrees": found["elevation_spread_degrees"],
        "points": metrics.get("points"),
        "reprojection_px": metrics.get("mean_reprojection_px"),
        "food_points": (receipt.get("food_metrics") or {}).get("food_points_kept"),
        "seconds": receipt.get("elapsed_seconds"),
        "plan_status": found["status"],
        "shots": [
            {k: s.get(k) for k in ("label", "kind", "azimuth", "elevation", "text")}
            for s in found["shots"]
        ],
        "more": found["more"],
    }


def replay(args) -> dict:
    from backend.level_generation import Generation

    frames = Path(args.frames)
    reference = _reference(Path(args.reference))
    output = Path(args.output)
    output.mkdir(parents=True)
    store = Generation(output / "state", args.level)
    session = [f"{name}.jpg" if not name.endswith(".jpg") else name for name in args.start]
    used = set(session)
    rng = random.Random(args.seed)
    rounds = []
    receipt = _wait(store, store.submit(_encode(frames, session)))
    found = plan(receipt)
    rounds.append({"round": 0, "added": session.copy(), **_row(receipt, found)})
    for number in range(1, args.rounds + 1):
        if found["status"] == "complete" or not found["shots"]:
            break
        taken, notes = _take(found["shots"], receipt, session, reference, used)
        if args.baseline == "random":
            for name in taken:
                used.discard(name)
            pool = [name for name in reference["names"] if name not in used]
            taken = sorted(rng.sample(pool, min(len(taken), len(pool))))
            used.update(taken)
            notes = [{"result": "random", "frame": name} for name in taken]
        if not taken:
            rounds.append({"round": number, "stopped": "no planned shot is in the recording"})
            break
        child = store.submit(
            _encode(frames, session) + _encode(frames, taken),
            {"kind": "added", "run": receipt["id"], "earlier_photos": len(session)},
        )
        parent, receipt = receipt, _wait(store, child)
        session += taken
        found = plan(receipt)
        rounds.append(
            {
                "round": number,
                "added": taken,
                "shots_taken": notes,
                "progress": {
                    k: v for k, v in (progress(parent, receipt) or {}).items() if k != "shots"
                },
                **_row(receipt, found),
            }
        )
    return {
        "method": "adaptive-capture-replay-v1",
        "level": args.level,
        "baseline": args.baseline,
        "seed": args.seed,
        "frames": {
            name: sha256((frames / name).read_bytes()).hexdigest() for name in sorted(set(session))
        },
        "reference": {
            "summary_sha256": sha256(Path(args.reference).read_bytes()).hexdigest(),
            "registered": len(reference["names"]),
            "span_degrees": round(
                360
                - max(
                    (b - a) % 360
                    for a, b in zip(
                        sorted(reference["azimuth"].values()),
                        sorted(reference["azimuth"].values())[1:]
                        + sorted(reference["azimuth"].values())[:1],
                        strict=True,
                    )
                ),
                1,
            ),
        },
        "rounds": rounds,
        "python": sys.version.split()[0],
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="adaptive_capture", description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    show = commands.add_parser("plan", help="print the next-photo plan of a saved run.json")
    show.add_argument("receipt")
    run = commands.add_parser("replay", help="replay the adaptive loop on recorded frames")
    run.add_argument("frames")
    run.add_argument("reference")
    run.add_argument("output", help="new folder (must not exist)")
    run.add_argument("--start", required=True, type=lambda v: v.split(","))
    run.add_argument("--rounds", type=int, default=3)
    run.add_argument("--level", default="colmap-sparse-v2-foodmask")
    run.add_argument("--baseline", choices=("plan", "random"), default="plan")
    run.add_argument("--seed", type=int, default=1)
    run.add_argument(
        "--step", type=float, help="experiment: planned angle between photos (default STEP)"
    )
    args = parser.parse_args(argv)
    if args.command == "plan":
        found = plan(json.loads(Path(args.receipt).read_text("utf-8")))
        if found is None:
            raise SystemExit("This run has no plan (still processing or no photos).")
        found = {k: v for k, v in found.items() if k != "geometry"}
        print(json.dumps(found, indent=2))
        return 0
    if args.step:  # experiment knob: the planner reads these module values at call time
        capture_plan.STEP = args.step
        capture_plan.OPEN = args.step * 1.5
        capture_plan.FILLED = args.step / 2
    report = replay(args)
    report["step_degrees"] = capture_plan.STEP
    (Path(args.output) / "replay.json").write_text(json.dumps(report, indent=2), "utf-8")
    for entry in report["rounds"]:
        print(
            json.dumps(
                {
                    k: entry.get(k)
                    for k in (
                        "round",
                        "photos",
                        "linked",
                        "distinct",
                        "span_degrees",
                        "largest_gap_degrees",
                        "points",
                        "plan_status",
                    )
                }
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
