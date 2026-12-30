"""Run with .venv/Scripts/python.exe -B integration/e06/check.py."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent))
import frames
from bridge import FILES, FRAME, METHODS, PIN, ROOT, create_app, runtime

RESULTS = "research/fa_monbv/results/poc01/20261230T183944_698006Z/"


def published(Planner, grid, poc01):
    """Repeat every decision of the published PoC-01 run and compare paths and scores."""

    def read(name):
        return json.loads(
            subprocess.check_output(["git", "show", PIN + ":" + RESULTS + name], cwd=ROOT)
        )

    recorded = read("summary.json")["meta"]
    np.testing.assert_array_equal(grid, recorded["grid_deg"])
    for name, code in recorded["code_sha256"].items():  # recorded on Windows with CRLF line ends
        path = next((f for f in FILES if f.endswith("/" + name)), None)
        if path:
            data = subprocess.check_output(
                ["git", "show", PIN + ":research/fa_monbv/src/fa_monbv/" + path], cwd=ROOT
            )
            assert hashlib.sha256(data.replace(b"\n", b"\r\n")).hexdigest() == code, name
    plan, steps, widest = Planner(grid), 0, 0.0
    for food in ("burger", "sandwich", "cupcake"):
        for method, runs in read(food + "_runs.json").items():
            if method == "oracle":  # reads the reference, so it is not a decision
                continue
            for row in runs:
                for k, step in enumerate(row["steps"]):
                    past = tuple(row["path"][: k + 2])
                    j, scores = plan.decide(
                        "shape" if method == "constant" else method,
                        past, h=step["h"], beta=1.0, seed=row["seed"],
                    )  # fmt: skip
                    assert j == step["j"] == row["path"][k + 2], (food, method, k)
                    widest = max(widest, float(np.abs(scores[step["left"]] - step["raw"]).max()))
                    steps += 1
    assert widest < 1e-12, widest
    for target in ("cheese", "bun-top"):
        preset = read(f"preset_burger_{target}.json")
        j, _ = poc01.guided(plan, preset["pair"], None)
        k, active = poc01.guided(plan, preset["pair"], target)
        assert active == preset["manual"]["active"]
        assert [j, k] == [r["j"] for r in preset["manual"]["rows"]]
        total, overlap, score = poc01.explain(plan, preset["pair"])
        for row in preset["vertical"]:
            got = [total[row["j"]], overlap[row["j"]], score[row["j"]]]
            np.testing.assert_allclose(
                got, [row["total"], row["overlap"], row["score"]], atol=1e-12
            )
    print("Published PoC-01 run repeated:", steps, "decisions, widest score difference", widest)


def run():
    os.environ.pop("MENUAR_E06", None)
    url = "/e06/compare"
    with TestClient(create_app(), base_url="http://127.0.0.1") as off:
        assert not off.get("/health").json()["enabled"]
        assert off.post(url, json={}).status_code == 403
    os.environ["MENUAR_E06"] = "1"
    with TestClient(create_app(), base_url="http://127.0.0.1") as client:
        Planner, views, hashes, poc01 = runtime()
        grid = np.vstack([views.candidates(32, high=80, rings=4), [0.0, 90.0]])
        poses = [dict(id=str(i), az=float(a), el=float(e)) for i, (a, e) in enumerate(grid)]
        case = dict(frame=FRAME, source="simulation", poses=poses, history=["8", "10"])

        def post(payload):
            return client.post(url, json=payload)

        for bad in [
            dict(history=[]),
            dict(history=["bad"]),
            dict(history=["8", "8"]),
            dict(history=[p["id"] for p in poses]),
            dict(frame="y_up"),
            dict(h=2),
            dict(target="patty"),
            dict(poses=poses + [dict(poses[0], id="other")]),
            dict(poses=[dict(poses[0], el=-1)] + poses[1:]),
        ]:
            assert post(case | bad).status_code == 422, bad
        answer = post(case).raise_for_status().json()
        opts = answer["options"]
        assert opts["mad"]["target"]["id"] == "5"
        assert opts["support"]["target"]["id"] == "21"
        assert opts["support"] == opts["shape"] and answer["shapeFallback"]
        direct = Planner(grid)
        n = 0
        for method in METHODS:
            past = [8, 10]
            for _ in range(10):
                j, scores = direct.decide(method, past, h=0.7)
                response = (
                    post(case | dict(history=list(map(str, past)), h=0.7)).raise_for_status().json()
                )
                item = response["options"][method]
                assert (
                    item["target"]["id"] == str(j) and item["score"] == scores[j] and j not in past
                )
                past.append(j)
                n += 1
        print("Reference 5/21, disabled, fallback, 9 invalid cases, exact decisions", n)
        published(Planner, grid, poc01)
        out = ROOT / ".local" / "e06" / PIN[:8]
        (out / "simulation").mkdir(parents=True, exist_ok=True)
        (out / "simulation" / "parity.json").write_text(
            json.dumps(dict(answer=answer, hashes=hashes, exact=n), indent=2)
        )
        (out / "recorded").mkdir(exist_ok=True)
        bench = ROOT / ".local/menuar-data/engine-runs/product-benchmark"
        for folder in sorted(bench.glob("real-burger-*-90")):
            path = folder / "outline-hull-v2/output/trace.npz"
            if not path.exists():
                print(folder.name, "no trace")
                continue
            with np.load(path, allow_pickle=False) as data:
                candidates = []
                for i, name in enumerate(data["names"]):
                    cam = data[f"camera{i}"]
                    R, t = frames.from_display(data["display_to_world"], cam[:, 3:6], cam[:, 6])
                    x, y, z, _ = np.linalg.solve(
                        data["display_to_world"], np.r_[-cam[:, 3:6].T @ cam[:, 6], 1.0]
                    )
                    place = frames.station(R, t, unit="display")
                    if place is None:
                        assert y < 0
                        continue
                    # two separate ways to the same angles: the planner's own and ours
                    np.testing.assert_allclose(
                        [place.az, place.el], views.angles([x, -z, y]), atol=1e-6
                    )
                    candidates.append(place.view(str(name)))
            candidates.sort(key=lambda p: p["id"])
            events = []
            for k in range(2, len(candidates)):
                payload = dict(
                    frame=FRAME,
                    source="recorded",
                    poses=candidates,
                    history=[p["id"] for p in candidates[:k]],
                )
                row = post(payload).raise_for_status().json()
                assert all(
                    v["target"]["id"] not in payload["history"] for v in row["options"].values()
                )
                events.append(row)
            report = dict(
                pin=PIN,
                source="uCO3D CC BY 4.0, https://github.com/facebookresearch/uco3d",
                traceSha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                poses=candidates,
                events=events,
            )
            (out / "recorded" / (folder.name + ".json")).write_text(json.dumps(report, indent=2))
            print(folder.name, len(candidates), len(events), "prefixes")


if __name__ == "__main__":
    run()
