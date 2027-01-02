"""The real product server, bridge and observer together, with photos of known cameras.

    .venv/Scripts/python.exe -B integration/e06/session_test.py

A throwaway database, a real account and uploads through the product's own API. The photos are
drawn from the printed sheet with exactly known cameras (tests/capture_scene.py): no real food.
"""

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / ".local/product/deps"), str(Path(__file__).resolve().parent)]

import contract  # noqa: E402
import frames  # noqa: E402
import numpy as np  # noqa: E402
from observer import LIVE, Observer, camera_pose  # noqa: E402

BRIDGE = [sys.executable, "-B", str(Path(__file__).with_name("bridge.py"))]
ORIGIN = "http://127.0.0.1:5181"


def jpeg(image) -> bytes:
    import cv2

    return cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()


def sign_in(client, API):
    client.post(
        API + "/account/sign-up",
        json=dict(email="a@example.test", password="local-test-password", name="Test"),
    ).raise_for_status()
    place = client.get(API + "/restaurant").json()
    for key in ("id", "onboarded"):
        place.pop(key)
    client.put(API + "/restaurant", json=place | dict(name="Cafe", slug="cafe")).raise_for_status()
    menu = client.post(API + "/categories", json={"name": "Lunch"}).json()["id"]
    dish = dict(
        categoryId=menu, name="Pie", priceMinor=800, ingredients=[], allergens=[], diets=[],
        allergensConfirmed=True, available=True, description="",
    )  # fmt: skip
    return client.post(API + "/dishes", json=dish).raise_for_status().json()["id"]


def wait(port: int) -> None:
    from http.client import HTTPConnection

    for _ in range(150):
        link = HTTPConnection("127.0.0.1", port, timeout=0.3)
        try:
            link.request("GET", "/health")
            link.getresponse().read()
            return
        except OSError:
            time.sleep(0.1)
        finally:
            link.close()
    raise RuntimeError("The bridge did not start")


def run() -> None:
    from fastapi.testclient import TestClient

    from backend.product_server import API, create_app
    from tests import capture_scene as scene

    os.environ["MENUAR_E06"] = "1"
    camera, page = scene.camera(), scene.texture(scene.JOIN)
    rng = np.random.default_rng(7)

    def take(az, el):
        R, t = scene.look(az, min(el, 86), 480 + rng.uniform(-30, 30), roll=rng.uniform(-3, 3))
        return frames.station(R, t), jpeg(scene.photo(page, camera, R, t, seed=int(az) % 360))

    with TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        root = Path(folder)
        app = create_app(root)
        with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
            dish = sign_in(client, API)
            sid = client.post(API + "/capture-sessions", json={"dishId": dish}).json()["id"]
            name = hashlib.sha256(sid.encode()).hexdigest() + ".json"
            look = Observer(root / "product.sqlite", root / "e06")
            assert look.poll() == 0

            here = f"{API}/capture-sessions/{sid}"

            def upload(data, **guided):
                answer = client.post(
                    here + "/frames", files={"image": ("a.jpg", data)}, data=guided
                )
                return answer if guided else answer.raise_for_status().json()

            def told():
                """What an open page hears: the decision the server found valid."""
                with client.websocket_connect(
                    ORIGIN.replace("http", "ws") + here + "/guidance", headers={"Origin": ORIGIN}
                ) as ws:
                    return ws.receive_json()

            def phone_pose(place, event):
                """The pose a phone would send. Here it is the known camera, not a tracker."""
                now = event["serverTime"]
                lens = contract.Calibration(**event["research"]["calibration"])
                found = dict(knowledge="measured")
                return camera_pose(found, place, now, lens).model_dump(mode="json")

            with subprocess.Popen(BRIDGE) as bridge:
                try:
                    wait(5196)
                    truth, off, late, az, el = [], [], [], 262.0, 32.0
                    for count in range(1, 11):  # a person who follows the advice, not exactly
                        real, data = take(az, el)
                        _, extra = take((az + 2) % 360, el)
                        if count == 1:
                            session = upload(data)
                        else:  # arrive, take the photo for this decision, and never a second one
                            event = told()
                            ident = event["research"]["decision"]["decisionId"]
                            pose = phone_pose(real, event)
                            early = upload(data, decisionId=ident, pose=json.dumps(pose))
                            assert early.status_code == 409, early.text
                            answer = client.post(
                                here + "/decision-events",
                                json=dict(decisionId=ident, event="REACHED", pose=pose),
                            ).raise_for_status()
                            assert answer.json()["accepted"], answer.text
                            answer = upload(data, decisionId=ident, pose=json.dumps(pose))
                            session = answer.raise_for_status().json()
                            again = upload(extra, decisionId=ident, pose=json.dumps(pose))
                            assert again.status_code == 409, again.text
                        assert session["acceptedCount"] == count, session
                        began = time.perf_counter()
                        assert look.poll() == 1 and look.poll() == 0
                        late.append(time.perf_counter() - began)
                        while look.look():  # the idle work between two photos, as in main()
                            pass
                        truth.append(real)
                        text = (root / "e06/live" / name).read_text()
                        live = json.loads(text)
                        assert live["format"] == LIVE and live["acceptedCount"] == count
                        assert sid not in text and "@" not in text and len(text) < 16384
                        assert live["state"] == "advice", live
                        seen = dict(az=live["position"]["az"], el=live["position"]["el"])
                        off.append(
                            float(
                                np.degrees(
                                    np.arccos(
                                        min(
                                            1,
                                            frames.direction(**seen)
                                            @ frames.direction(real.az, real.el),
                                        )
                                    )
                                )
                            )
                        )
                        goal = live["target"]
                        print(
                            count,
                            "at",
                            seen,
                            "error",
                            round(off[-1], 2),
                            "next",
                            goal,
                            live["move"],
                        )
                        az, el = (
                            goal["az"] + rng.uniform(-5, 5),
                            float(np.clip(goal["el"] + rng.uniform(-4, 4), 5, 86)),
                        )
                    assert max(off) < 0.5, off
                    # a photo without the sheet: the position is lost and nothing is advised
                    _, data = take(20, 40)
                    blind = scene.photo(
                        np.full_like(page, 200), camera, *scene.look(20, 45, 480), seed=3
                    )
                    blind[::40] = 60  # table texture, so that the product's own checks accept it
                    if upload(jpeg(blind))["acceptedCount"] == 11:
                        look.poll()
                        live = json.loads((root / "e06/live" / name).read_text())
                        assert live["state"] == "no_pose" and live["target"] is None, live
                        print("lost position gives no advice:", live["reason"])
                    else:
                        raise AssertionError("the photo without a sheet was not accepted")
                finally:
                    bridge.terminate()
                    bridge.wait(10)
            upload(data)
            look.poll()  # bridge is off now: the product goes on and nothing is advised
            live = json.loads((root / "e06/live" / name).read_text())
            assert live["state"] == "no_advice" and live["reason"] == "provider_unreachable", live
            record = json.loads((root / "e06/sessions" / name).read_text())
            with closing(sqlite3.connect(root / "product.sqlite")) as db:
                actions = {r[0] for r in db.execute("SELECT action FROM product_events")}
                names = [
                    json.loads(r[0])["provider"]
                    for r in db.execute("SELECT record FROM product_decisions")
                ]
            assert set(names) == {"screening-v2"}, "the product's own decision must stand"
            assert actions <= {"correct", "retake", "stop_incomplete"}
            client.delete(f"{API}/capture-sessions/{sid}").raise_for_status()
            look.poll()
            assert not list((root / "e06").glob("*/*.json")), "a deleted capture leaves no record"
    print("photos", len(record["photos"]), "largest direction error", round(max(off), 2), "deg,",
          "slowest advice", round(max(late), 2), "s; product decisions unchanged; deleted with the capture")  # fmt: skip


if __name__ == "__main__":
    run()
