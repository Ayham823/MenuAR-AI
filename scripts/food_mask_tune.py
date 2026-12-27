"""Choose every setting of ``box-cut-v3`` by one recorded search, on photos whose licence allows it.

    python -m scripts.food_mask_tune MANIFEST.json FIRST.json [--workers 2]
    python -m scripts.food_mask_tune MANIFEST.json SECOND.json --after FIRST.json

The first call searches the colours, the choice, the finer cut and the trimming. The second goes
through the sizes and colour counts in ``REST``, one after the other, and keeps the best value.

The search refuses to start if a tune photo has any licence other than CC BY 4.0. Every dish counts
the same, however many photos it has. The ranges are wide and include "off" for each step, so a step
stays only if it helps on these photos. It prints the chosen values, which go into
``ai.food_cut.PARAMETERS`` by hand.
"""

import argparse
import itertools
import json
from collections import defaultdict
from functools import partial
from multiprocessing import Pool
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from ai import food_cut
from scripts.food_mask_score import compare

LICENCE = "CC BY 4.0"
SEEDS = (34, 1)
COLOUR = list(itertools.product((0.35, 0.6, 1.0), (1.0, 1.5, 2.0), (0.5, 0.6)))
MOST = 28
LIMITS = {
    "edge_share": 8.0,
    "edge_contrast": 0.08,
    "support_spread": -0.08,
    "rim_differs_from_core": -0.08,
    "off_centre": -6.0,
    "solid": 4.0,
    "touches_border": -6.0,
    "tiny": -2.0,
    "colourful": 0.4,
    "cold": -0.4,
}
DRAWS, TOP = 6000, 60
REFINE = [(0, 0.2), *itertools.product((1, 2), (0.08, 0.14, 0.2, 0.26))]
TRIM = list(itertools.product((0.0, 0.06, 0.1, 0.15, 0.22), (0.6, 1.0), (0, 6, 12, 18)))
REST = {
    "work_long_edge": (240, 320, 400),
    "palette": (12, 20, 28),
    "palette_blend": (8, 14, 20),
    "first_cut_px": (110, 150, 200),
    "refine_px": (240, 320, 420),
    "trim_support_chroma_min": (10, 20, 30),
}
START = dict(food_cut.PARAMETERS)  # only for the settings that the search never changes


def tune_photos(manifest: Path) -> list[dict]:
    items = [i for i in json.loads(manifest.read_text("utf-8")) if i["split"] == "tune"]
    wrong = [i["id"] for i in items if i.get("licence") != LICENCE]
    if wrong or not items:
        raise SystemExit(f"Tune photos must all be {LICENCE}: {wrong or 'none found'}")
    return items


def score(mask, item, folder) -> float:
    values = compare(mask > 0, item, folder)
    return values["mask"] if "mask" in values else values["outline"]


def _open(item, folder):
    cv2.setNumThreads(1)
    return food_cut._bgr(np.asarray(Image.open(folder / item["photo"]).convert("RGB")))


def _set(chosen: dict, seed: int = SEEDS[0]):
    food_cut.SEED = seed
    food_cut.PARAMETERS.clear()
    food_cut.PARAMETERS.update(START | chosen)


def _full(small, bgr):
    return cv2.resize(small, bgr.shape[1::-1], interpolation=cv2.INTER_NEAREST)


def first(item: dict, folder: Path, options: list) -> list:
    """Overlap and facts of every candidate, for each colour setting and random start."""
    bgr, rows = _open(item, folder), []
    for (light, gain, apart), seed in itertools.product(options, SEEDS):
        _set(
            {
                "lightness_weight": light,
                "chroma_gain": gain,
                "proposal_overlap_max": apart,
                "proposals": MOST,
            },
            seed,
        )
        lab, colours = food_cut.prepare(bgr)
        found = []
        for place, box in enumerate(food_cut.propose(lab)):
            mask = food_cut._first_cut(colours, box)
            facts = None if mask is None else food_cut.describe(lab, mask)
            if facts:
                overlap = score(_full(mask, bgr), item, folder)
                found.append((place, overlap, [facts[n] for n in LIMITS]))
        rows.append(((light, gain, apart), seed, found))
    return rows


def second(item: dict, folder: Path, chosen: dict, options: list, refined: bool) -> list:
    """Overlap of the final mask for each option of the finer cut, or of the trimming."""
    bgr, rows = _open(item, folder), []
    for seed in SEEDS:
        _set(chosen, seed)
        found = food_cut.candidates(bgr)
        start = _full(found[0][1], bgr) if found else np.zeros(bgr.shape[:2], np.uint8)
        if refined and start.any():
            for _ in range(food_cut.PARAMETERS["refine_passes"]):
                start = food_cut.refine(bgr, start)
        for option in options:
            mask = start
            if refined and start.any():
                names = "trim_hue_distance", "trim_core_ratio", "trim_shadow_hue_degrees"
                food_cut.PARAMETERS.update(zip(names, option, strict=True))
                mask = food_cut.trim(bgr, start)
            elif start.any():
                food_cut.PARAMETERS["refine_band"] = option[1]
                for _ in range(option[0]):
                    mask = food_cut.refine(bgr, mask)
            rows.append((option, score(mask, item, folder)))
    return rows


def by_dish(values: list[tuple[str, float]]) -> float:
    groups = defaultdict(list)
    for group, value in values:
        groups[group].append(value)
    return float(np.mean([np.mean(v) for v in groups.values()]))


def best_option(items, results) -> tuple[tuple, list]:
    table = defaultdict(list)
    for item, rows in zip(items, results, strict=True):
        for option, value in rows:
            table[option].append((item["group"], value))
    ranked = sorted(((by_dish(v), o) for o, v in table.items()), reverse=True)
    return ranked[0][1], [[round(v, 4), list(o)] for v, o in ranked]


def search(manifest: Path, workers: int) -> dict:
    items, folder = tune_photos(manifest), manifest.parent
    with Pool(workers) as pool:
        run = partial(pool.map, chunksize=1)
        firsts = run(partial(first, folder=folder, options=COLOUR), items)
        reach = defaultdict(list)
        for item, rows in zip(items, firsts, strict=True):
            for colour, _, found in rows:
                for count in (12, 20, MOST):
                    top = max((v for place, v, _ in found if place < count), default=0.0)
                    reach[(*colour, count)].append((item["group"], top))
        reachable = sorted(((by_dish(v), o) for o, v in reach.items()), reverse=True)
        light, gain, apart, count = reachable[0][1]
        chosen = {
            "lightness_weight": light,
            "chroma_gain": gain,
            "proposal_overlap_max": apart,
            "proposals": count,
        }

        draws = np.random.default_rng(34).uniform(0, 1, (DRAWS, len(LIMITS)))
        draws[np.random.default_rng(35).uniform(size=draws.shape) < 0.2] = 0  # a term may be off
        weights = draws * np.array(list(LIMITS.values()))
        totals = defaultdict(list)
        cases = []
        for item, rows in zip(items, firsts, strict=True):
            for colour, _, found in rows:
                found = [f for f in found if f[0] < count]
                if colour != (light, gain, apart) or not found:
                    continue
                facts = np.array([f[2] for f in found])
                overlap = np.array([f[1] for f in found])
                cases.append((item["group"], facts, overlap))
                totals[item["group"]].append(overlap[(facts @ weights.T).argmax(0)])
        value = np.mean([np.mean(v, 0) for v in totals.values()], 0)
        # the middle of the best draws is steadier than the single best one
        middle = weights[np.argsort(-value)[:TOP]].mean(0)
        choice = dict(zip(LIMITS, (round(float(w), 3) for w in middle), strict=True))
        picked = [
            (g, float(o[(f @ np.array(list(choice.values()))).argmax()])) for g, f, o in cases
        ]
        chosen["choice"] = choice

        job = partial(second, folder=folder, chosen=chosen, options=REFINE, refined=False)
        (passes, band), refine_table = best_option(items, run(job, items))
        chosen |= {"refine_passes": passes, "refine_band": band}
        job = partial(second, folder=folder, chosen=chosen, options=TRIM, refined=True)
        trim, trim_table = best_option(items, run(job, items))
        names = "trim_hue_distance", "trim_core_ratio", "trim_shadow_hue_degrees"
        chosen |= dict(zip(names, trim, strict=True))
    return {
        "format": "menuar.food-mask-tune.v1",
        "licence": LICENCE,
        "photos": [{"id": i["id"], "dish": i["group"]} for i in items],
        "random_starts": list(SEEDS),
        "chosen": chosen,
        "best_candidate_available": [[round(v, 4), list(o)] for v, o in reachable],
        "choice_ranges": LIMITS,
        "choice_best_draw": round(float(value.max()), 4),
        "choice_middle_of_best": round(by_dish(picked), 4),
        "refine": refine_table,
        "trim": trim_table,
    }


def whole(job: tuple, folder: Path) -> float:
    """Overlap of the finished mask of one photo."""
    item, chosen, seed = job
    bgr = _open(item, folder)
    _set(chosen, seed)
    return score(food_cut.cut(bgr[..., ::-1]), item, folder)


def search_rest(manifest: Path, before: dict, workers: int) -> dict:
    items, folder = tune_photos(manifest), manifest.parent
    chosen, table, known = dict(before["chosen"]), {}, {}
    with Pool(workers) as pool:
        for name, values in REST.items():
            table[name] = []
            for value in values:
                trial = START | chosen | {name: value}
                key = json.dumps(trial, sort_keys=True)
                if key not in known:
                    jobs = [(i, trial, seed) for seed in SEEDS for i in items]
                    found = pool.map(partial(whole, folder=folder), jobs, chunksize=1)
                    known[key] = by_dish(
                        [(j[0]["group"], v) for j, v in zip(jobs, found, strict=True)]
                    )
                table[name].append([round(known[key], 4), value])
                print(name, table[name][-1], flush=True)
            chosen[name] = max(table[name])[1]
    return before | {
        "chosen": chosen,
        "rest": table,
        "final_tune_mean": round(max(known.values()), 4),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--after", type=Path, help="result of the first search")
    options = parser.parse_args(argv)
    if options.output.exists():
        raise SystemExit(f"{options.output} exists; earlier results are kept.")
    if options.after:
        before = json.loads(options.after.read_text("utf-8"))
        result = search_rest(options.manifest, before, options.workers)
    else:
        result = search(options.manifest, options.workers)
    options.output.write_text(json.dumps(result, indent=1) + "\n", "utf-8")
    print(json.dumps(result["chosen"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
