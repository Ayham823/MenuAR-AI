"""Compare CPU matchers over neighbouring views of one approved multi-view object.

Runs ``scripts.compare_capture`` on every pair ``(i, i + step)`` of the sorted images in a
folder, optionally restricted by derived foreground images with the same file names, and
writes ``pairs.jsonl`` plus ``summary.json`` into a new output directory. Engineering
diagnostics only: calibration is unverified and physical scale is unknown.
"""

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path
from statistics import median

from scripts.compare_capture import EXTRA_METHODS, METHODS, compare

SUFFIXES = {".png", ".jpg", ".jpeg"}


def natural(path: Path) -> list:
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", path.name)]


def images(folder: Path, select: tuple[int, int] | None = None) -> list[Path]:
    """Images in natural order (2 before 10); select is a 1-based inclusive range."""
    found = sorted(
        (p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in SUFFIXES),
        key=natural,
    )
    if select is not None:
        first, last = select
        if not 1 <= first <= last <= len(found):
            raise ValueError(f"selection {first}:{last} outside 1:{len(found)}")
        found = found[first - 1 : last]
    if len(found) < 2:
        raise ValueError(f"need at least two images in {folder}")
    return found


def pairs(count: int, step: int, wrap: bool) -> list[tuple[int, int]]:
    if step < 1:
        raise ValueError("step must be at least 1")
    last = count if wrap else count - step
    return [(i, (i + step) % count) for i in range(max(last, 0)) if (i + step) % count != i]


def all_pairs(count: int) -> list[tuple[int, int]]:
    """Every unordered pair, for handheld captures whose views have no ring order."""
    return [(i, j) for i in range(count) for j in range(i + 1, count)]


def linked_groups(records: list[dict], method: str) -> list[list[str]]:
    """Views joined by overlap_supported pairs for one method, largest group first."""
    parent: dict[str, str] = {}

    def find(view: str) -> str:
        while parent.setdefault(view, view) != view:
            view = parent[view]
        return view

    for record in records:
        find(record["first"]), find(record["second"])
        for result in record["methods"]:
            if result["method"] == method and result["status"] == "overlap_supported":
                parent[find(record["first"])] = find(record["second"])
    groups: dict[str, list[str]] = {}
    for view in parent:
        groups.setdefault(find(view), []).append(view)
    return sorted(groups.values(), key=lambda group: (-len(group), group))


def summarize(records: list[dict]) -> dict:
    """Per method: pair count, supported pairs, medians and linked view groups."""
    summary: dict[str, dict] = {}
    for record in records:
        for result in record["methods"]:
            entry = summary.setdefault(
                result["method"],
                {"pairs": 0, "overlap_supported": 0, "unavailable": 0, "_t": [], "_i": []},
            )
            entry["pairs"] += 1
            if result["status"] == "unavailable":
                entry["unavailable"] += 1
                continue
            entry["overlap_supported"] += result["status"] == "overlap_supported"
            entry["_t"].append(result["tentative_matches"])
            entry["_i"].append(result.get("epipolar_inliers", 0))
    for method, entry in summary.items():
        tentative, inliers = entry.pop("_t"), entry.pop("_i")
        entry["median_tentative_matches"] = median(tentative) if tentative else None
        entry["median_epipolar_inliers"] = median(inliers) if inliers else None
        groups = linked_groups(records, method)
        entry["linked_groups"] = len(groups)
        entry["largest_linked_group"] = len(groups[0]) if groups else 0
    return summary


def run(
    folder: Path,
    out: Path,
    step: int = 1,
    wrap: bool = False,
    mask_dir: Path | None = None,
    methods: tuple[str, ...] = METHODS,
    mask_prefix: str = "",
    select: tuple[int, int] | None = None,
    every_pair: bool = False,
) -> dict:
    views = images(folder, select)
    plan = all_pairs(len(views)) if every_pair else pairs(len(views), step, wrap)
    out.mkdir(parents=True, exist_ok=False)
    records = []
    with (out / "pairs.jsonl").open("x", encoding="utf-8") as stream:
        for a, b in plan:
            masks = None
            if mask_dir is not None:
                masks = (
                    mask_dir / (mask_prefix + views[a].name),
                    mask_dir / (mask_prefix + views[b].name),
                )
            report = compare((views[a], views[b]), mask_paths=masks, methods=methods)
            record = {"first": views[a].name, "second": views[b].name, **report}
            stream.write(json.dumps(record, allow_nan=False) + "\n")
            records.append(record)
    listing = "\n".join(f"{p.name} {sha256(p.read_bytes()).hexdigest()}" for p in views)
    summary = {
        "schema": "menuar.sequence-comparison.v1",
        "folder_listing_sha256": sha256(listing.encode("utf-8")).hexdigest(),
        "views": [p.name for p in views],
        "step": None if every_pair else step,
        "wrap": False if every_pair else wrap,
        "all_pairs": every_pair,
        "foreground_masks": mask_dir is not None,
        "calibration": "unverified",
        "physical_scale": "unknown",
        "methods": summarize(records),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", "utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="new output directory")
    parser.add_argument("--step", type=int, default=1)
    parser.add_argument(
        "--wrap", action="store_true", help="also pair the last view with the first"
    )
    parser.add_argument(
        "--all-pairs", action="store_true", help="every unordered pair; ignores --step/--wrap"
    )
    parser.add_argument("--mask-dir", type=Path, help="derived foreground images, same names")
    parser.add_argument("--mask-prefix", default="", help="prefix of foreground file names")
    parser.add_argument("--select", help="1-based inclusive range of sorted views, e.g. 1:12")
    parser.add_argument(
        "--methods", nargs="+", choices=METHODS + EXTRA_METHODS, default=list(METHODS)
    )
    args = parser.parse_args()
    select = tuple(int(x) for x in args.select.split(":")) if args.select else None
    summary = run(
        args.folder,
        args.out,
        args.step,
        args.wrap,
        args.mask_dir,
        tuple(args.methods),
        args.mask_prefix,
        select,
        args.all_pairs,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
