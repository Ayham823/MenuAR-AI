"""Run the next-photo benchmark on recorded scenes and compare the methods."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/benchmarks/next-photo-v1.json"
METRICS = ("f_score_5", "completeness_5", "linked_share")


def dump(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(value, indent=1), "utf-8")
    part.replace(path)


def measure(scene, taken, samples: int) -> dict:
    """Scores of the model made from ``taken``; None where there is no usable model."""
    from ai.geometry_score import score_mesh

    mesh = scene.build(taken)
    if mesh is None or not len(mesh[1]):
        return {"f_score_5": None, "completeness_5": None, "model": False}
    s = score_mesh(mesh, scene.reference, scene.up, count=samples)
    return {
        "model": True,
        "f_score_5": s["f_score"]["5mm"],
        "f_score_2": s["f_score"]["2mm"],
        "completeness_5": s["completeness"]["within"]["5mm"],
        "completeness_2": s["completeness"]["within"]["2mm"],
        "accuracy_median": s["accuracy"]["median_mm"],
        "accuracy_p90": s["accuracy"]["p90_mm"],
    }


def play(scene, starts, photos, config, methods=None) -> list[dict]:
    """Every method from every start. The fixed path is planned again for each photo count."""
    from ai.view_benchmark import METHODS, run

    rows, scored = [], {}
    for start in starts:
        for method in methods or METHODS:
            for seed in config["random_seeds"] if method == "random" else [0]:
                goals = photos if method == "fixed" else [max(photos)]
                for goal in goals:
                    clock = monotonic()
                    path = run(scene, method, start, goal, seed)
                    spent = round(monotonic() - clock, 2)
                    for n in [goal] if method == "fixed" else photos:
                        taken = path["taken"][:n]
                        key = tuple(sorted(taken))
                        if key not in scored:
                            scored[key] = measure(scene, taken, config["score_samples"])
                        linked = path["steps"][min(n, len(path["steps"]) + len(start) - 1)
                                               - len(start)]["linked"]  # fmt: skip
                        rows.append(
                            {
                                "scene": scene.name,
                                "start": [scene.names[i] for i in start],
                                "method": method,
                                "seed": seed,
                                "photos": n,
                                "taken": [scene.names[i] for i in taken],
                                "linked_share": round(linked / n, 4),
                                "moved_deg": path["moved_deg"] if n == goal else None,
                                "choose_s": spent if n == goal else None,
                                **scored[key],
                            }
                        )
            print(scene.name, scene.names[start[0]], method, "done", flush=True)
    return rows


def scanned(root: Path, scene: str, item: str, config: dict, loaded=None):
    from ai.view_scenes import ScannedObject, load_hilo

    views, depths, scans, files = loaded or load_hilo(root, scene)
    made = ScannedObject(item, views, depths, scans[item], files)
    rules = config["scanned"]
    starts = [
        tuple(made.names.index(f"arc{a}_image{i}") for i in rules["start_images"])
        for a in rules["start_arcs"]
    ]
    return made, starts, rules["photos"]


def food(prepared: Path, clip: str, work: Path, config: dict):
    from ai.view_scenes import FoodVideo

    rules = config["food"]
    made = FoodVideo(clip, prepared / clip, work, rules["step_deg"])
    starts = [
        tuple((s + k) % len(made.names) for k in rules["start_offsets"]) for s in rules["starts"]
    ]
    return made, starts, rules["photos"]


def finish(made, starts, photos, config, out: Path) -> None:
    clock = monotonic()
    ceiling = measure(made, tuple(range(len(made.names))), config["score_samples"])
    result = {
        "version": config["version"],
        "scene": made.name,
        "pool": len(made.names),
        "reference_moved_mm": getattr(made, "shift", None),
        "all_photos": ceiling,
        "rows": play(made, starts, photos, config),
    }
    result["seconds"] = round(monotonic() - clock)
    dump(out, result)


def report(folder: Path) -> dict:
    from ai.view_benchmark import VERSION, compare, digest

    out = {"version": VERSION, "groups": {}}
    for group in sorted(p for p in folder.iterdir() if p.is_dir()):
        files = [json.loads(p.read_text("utf-8")) for p in sorted(group.glob("*.json"))]
        if not files:
            continue
        rows = [r for f in files for r in f["rows"]]
        picks = [[r[k] for k in ("scene", "method", "seed", "photos", "taken")] for r in rows]
        scores = [[r[m] for m in METRICS] for r in rows]
        walks: dict = {}
        for r in rows:
            if r["moved_deg"] is not None and r["photos"] == max(x["photos"] for x in rows):
                walks.setdefault(r["method"], []).append(r["moved_deg"])
        out["groups"][group.name] = {
            "scenes": [f["scene"] for f in files],
            "models": len(rows),
            "without_model": sum(not r["model"] for r in rows),
            "all_photos": {f["scene"]: {k: f["all_photos"][k] for k in METRICS[:2]} for f in files},
            "reference_moved_mm": {f["scene"]: f["reference_moved_mm"] for f in files},
            "results": {m: compare(rows, m) for m in METRICS},
            "camera_travel_deg": {m: round(sum(v) / len(v)) for m, v in walks.items()},
            "digest": digest([picks, scores]),
        }
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=CONFIG)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("scanned", help="run HILO objects")
    p.add_argument("dataset", type=Path, help="HILO_Dataset folder")
    p.add_argument("out", type=Path)
    p.add_argument("--scene", required=True)
    p.add_argument("--objects", nargs="*", help="default: every object")
    p = commands.add_parser("prepare", help="find and match features of one food video once")
    p.add_argument("clip", type=Path, help="folder with photos, masks and sparse")
    p.add_argument("out", type=Path)
    p = commands.add_parser("food", help="run prepared food videos")
    p.add_argument("prepared", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--clips", nargs="*")
    p = commands.add_parser("report", help="compare the methods over all finished scenes")
    p.add_argument("out", type=Path)
    p.add_argument("json", type=Path, help="new file")
    args = parser.parse_args(argv)
    config = json.loads(args.config.read_text("utf-8"))

    if args.command == "prepare":
        from ai.view_scenes import prepare_video

        prepare_video(args.clip / "photos", args.clip / "masks", args.clip / "sparse", args.out)
    elif args.command == "scanned":
        from ai.view_scenes import load_hilo

        loaded = load_hilo(args.dataset, args.scene)
        for item in args.objects or sorted(loaded[2]):
            file = args.out / args.scene / f"{item}.json"
            if not file.exists():  # finished scenes are kept, so a stopped run can go on
                finish(*scanned(args.dataset, args.scene, item, config, loaded), config, file)
    elif args.command == "food":
        for clip in args.clips or config["food"]["clips"]:
            file = args.out / "food" / f"{clip}.json"
            if not file.exists():
                work = args.out / "work" / clip
                finish(*food(args.prepared, clip, work, config), config, file)
    else:
        if args.json.exists():
            raise SystemExit(f"{args.json} exists; choose a new file")
        result = report(args.out)
        dump(args.json, result)
        for name, group in result["groups"].items():
            for metric in METRICS[:2]:
                print(name, metric)
                for n, row in group["results"][metric].items():
                    print(f"  {n:>3} photos", row["mean"])
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    raise SystemExit(main())
