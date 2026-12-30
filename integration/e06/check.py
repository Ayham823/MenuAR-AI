"""Run with .venv/Scripts/python.exe -B integration/e06/check.py."""

import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import FRAME, METHODS, PIN, ROOT, create_app, runtime


def run():
    os.environ.pop("MENUAR_E06", None)
    url = "/e06/compare"
    with TestClient(create_app(), base_url="http://127.0.0.1") as off:
        assert not off.get("/health").json()["enabled"]
        assert off.post(url, json={}).status_code == 403
    os.environ["MENUAR_E06"] = "1"
    with TestClient(create_app(), base_url="http://127.0.0.1") as client:
        Planner, views, hashes = runtime()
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
        print("Reference 5/21, disabled, fallback, 8 invalid cases, exact decisions", n)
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
                inv = np.linalg.inv(data["display_to_world"])
                candidates = []
                for i, name in enumerate(data["names"]):
                    cam = data[f"camera{i}"]
                    center = -cam[:, 3:6].T @ cam[:, 6]
                    x, y, z, _ = inv @ np.r_[center, 1.0]
                    if y < 0:
                        continue
                    a, e = views.angles([x, -z, y])
                    candidates.append(dict(id=str(name), az=a, el=e))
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
