"""One JSON file for the research comparison page: real captures and the controlled experiment.

    .venv/Scripts/python.exe -B integration/e06/dashboard.py [--product <product root>]

Writes ``.local/e06/dashboard.json``. Captures and the experiment stay apart: captures show what
the methods would have advised, only the experiment has a score.
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean, median

from shadow import PIN

ROOT = Path(__file__).resolve().parents[2]
E06 = ROOT / ".local" / "e06"
LABELS = dict(
    in_order="No guidance (next frames)", even_walk="Even walk around the dish", random="Random",
    fixed="Fixed order", az_gap="Widest gap", mad="Farthest view (MAD)", support="Support",
    shape="Shape",
)  # fmt: skip


def experiment(folder: Path) -> dict | None:
    clips = [json.loads(p.read_text("utf-8")) for p in sorted(folder.glob("*.json"))]
    if not clips:
        return None
    from experiment import COUNTS

    methods = {}
    for method, label in LABELS.items():
        table = {}
        for score in ("unseen", "volume"):
            by_clip = {
                c["clip"]: [
                    mean(r[score][k] for r in c["rows"] if r["method"] == method)
                    for k in range(len(COUNTS))
                ]
                for c in clips
            }
            table[score] = dict(
                mean=[round(mean(v[k] for v in by_clip.values()), 4) for k in range(len(COUNTS))],
                clips={c: [round(x, 4) for x in v] for c, v in by_clip.items()},
            )
        methods[method] = dict(label=label) | table
    return dict(
        name="Next-view choice on real burgers", dataClass="real photos, uCO3D, CC BY 4.0",
        counts=list(COUNTS), clips=len(clips), starts=len({r["start"] for r in clips[0]["rows"]}),
        scores=dict(
            unseen="Median outline overlap in frames no method may pick",
            volume="Overlap with the outline hull of all frames, a reference and not the real food",
        ),
        ceiling={c["clip"]: round(c["ceiling"], 4) for c in clips}, methods=methods,
        limits=["Cameras are known in advance.", "Outlines ship with the data set.",
                f"Only {len(clips)} burgers.", "Outline hull at a coarse grid.",
                "No guidance means the next frames of the video, so it covers only a small arc.",
                "From 8 photos on the hull tolerates one wrong outline, which lowers some scores at 8."],
    )  # fmt: skip


def captures(folder: Path) -> list[dict]:
    out = []
    for path in sorted((folder / "sessions").glob("*.json")):
        record = json.loads(path.read_text("utf-8"))
        gaps = {}
        for photo in record["photos"]:
            for method, value in photo["shadow"].get("nextPhotoApartDeg", {}).items():
                gaps.setdefault(method, []).append(value)
        out.append(
            dict(
                id=record["id"][:12],
                photos=[
                    dict(
                        id=p["id"], knowledge=p["pose"]["knowledge"], reason=p["pose"].get("reason"),
                        az=p["pose"].get("az"), el=p["pose"].get("el"),
                        options=p["shadow"].get("options"),
                    )
                    for p in record["photos"]
                ],
                nextPhotoApartDegMedian={m: round(median(v), 1) for m, v in gaps.items()},
            )
        )  # fmt: skip
    return out


def build(product: Path) -> dict:
    return dict(
        format="menuar.e06-dashboard.v1", pin=PIN, created=datetime.now(UTC).isoformat(),
        captures=captures(product / "e06"), experiment=experiment(E06 / "experiment-v1"),
    )  # fmt: skip


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--product", type=Path, default=ROOT / ".local" / "product")
    value = build(parser.parse_args().product)
    E06.mkdir(parents=True, exist_ok=True)
    (E06 / "dashboard.json").write_text(json.dumps(value, indent=1, allow_nan=False), "utf-8")
    print(
        len(value["captures"]),
        "captures,",
        "experiment" if value["experiment"] else "no experiment yet",
    )
