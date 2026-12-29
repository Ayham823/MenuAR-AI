import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.product_rebuild import rebuild
from backend.product_server import API, create_app


class ProductTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.origin = "http://127.0.0.1:5181"
        self.api = self.client()
        self.credentials = dict(email="a@example.test", password="local-test-password")
        self.api.post(
            API + "/account/sign-up", json=dict(**self.credentials, name="Test")
        ).raise_for_status()

    def client(self):
        return self.enterContext(
            TestClient(create_app(self.root), base_url=self.origin, headers={"Origin": self.origin})
        )

    def dish(self):
        r = self.api.get(API + "/restaurant").json()
        r.pop("id")
        r.pop("onboarded")
        self.api.put(API + "/restaurant", json=dict(r, name="Cafe", slug="cafe")).raise_for_status()
        c = self.api.post(API + "/categories", json={"name": "Lunch"}).json()
        return (
            self.api.post(
                API + "/dishes",
                json=dict(
                    categoryId=c["id"],
                    name="Pie",
                    priceMinor=800,
                    ingredients=[],
                    allergens=[],
                    allergensConfirmed=True,
                    diets=[],
                    available=True,
                    description="",
                ),
            )
            .raise_for_status()
            .json()["id"]
        )

    def test_public_and_private(self):
        dish = self.dish()
        guest = self.client()
        path = API + "/public/menus/cafe"
        self.assertEqual(guest.get(path).status_code, 404)
        self.assertEqual(guest.get(API + "/dishes").status_code, 401)
        self.api.put(
            API + "/dishes/" + dish + "/publication", json={"published": True}
        ).raise_for_status()
        self.api.put(API + "/publication", json={"published": True}).raise_for_status()
        self.assertEqual(guest.get(path).json()["dishes"][0]["id"], dish)
        guest.post(
            API + "/account/sign-up", json=dict(self.credentials, email="b@example.test", name="B")
        ).raise_for_status()
        self.assertEqual(guest.get(API + "/dishes/" + dish).status_code, 404)
        self.api.patch(
            API + "/dishes/" + dish, json={"allergensConfirmed": False}
        ).raise_for_status()
        self.assertEqual(guest.get(path).json()["dishes"], [])

    def test_auth(self):
        self.assertEqual(
            self.api.post(
                API + "/account/sign-out", headers={"origin": "https://other.test"}
            ).status_code,
            403,
        )
        self.api.post(API + "/account/sign-out").raise_for_status()
        self.assertIsNone(self.api.get(API + "/account").json())
        self.assertEqual(
            self.api.post(
                API + "/account/sign-in", json=dict(self.credentials, password="bad-password")
            ).status_code,
            401,
        )
        self.api.post(API + "/account/sign-in", json=self.credentials).raise_for_status()
        self.assertEqual(self.api.get(API + "/account").json()["name"], "Test")

    def test_review_gate(self):
        from PIL import Image

        dish = self.dish()
        for i in range(4):
            Image.new("RGB", (64, 64), (60 * i, 80, 40)).save(self.root / f"{i}.jpg")

        def engine(folder, level, trial, images):
            output = folder / level / "output"
            output.mkdir(parents=True)
            for ext in ("glb", "usdz"):
                (output / ("test." + ext)).write_bytes(b"fixture")
            trial.update(status="succeeded", model="test", metrics={"triangles": 44})

        with patch("backend.product_rebuild.run_engine", engine):
            job = rebuild(self.credentials["email"], dish, self.root, root=self.root)
        model = self.api.get(API + "/models/" + job["modelId"]).json()
        path = model["assets"]["glbUrl"]
        guest = self.client()
        self.assertEqual(self.api.get(path).content, b"fixture")
        self.api.put(
            API + "/dishes/" + dish + "/publication", json={"published": True}
        ).raise_for_status()
        self.api.put(API + "/publication", json={"published": True}).raise_for_status()
        self.assertEqual(guest.get(path).status_code, 404)
        for approve, status in [(True, 200), (False, 404)]:
            self.api.post(
                API + "/models/" + model["id"] + "/review", json={"approve": approve}
            ).raise_for_status()
            self.assertEqual(guest.get(path).status_code, status)

    @unittest.skipUnless(find_spec("python_multipart"), "requires product HTTP extras")
    def test_frames(self):
        from io import BytesIO

        from PIL import Image

        dish = self.dish()
        sid = self.api.post(API + "/capture-sessions", json={"dishId": dish}).json()["id"]
        path = API + "/capture-sessions/" + sid
        image = BytesIO()
        Image.effect_noise((180, 180), 60).save(image, "JPEG")
        files = {"image": ("a.jpg", image.getvalue(), "image/jpeg")}
        photo = (
            self.api.post(API + "/dishes/" + dish + "/images", files=files, data={"alt": "Plate"})
            .raise_for_status()
            .json()
        )
        self.assertEqual(self.api.get(photo["url"]).status_code, 200)
        self.assertEqual(self.client().get(photo["url"]).status_code, 404)
        with self.api.websocket_connect(
            "ws://127.0.0.1:5181" + path + "/guidance", headers={"Origin": self.origin}
        ) as ws:
            first = ws.receive_json()
            self.assertIsNone(first["pose"]["value"])
            self.assertEqual(
                self.api.post(path + "/frames", files=files)
                .raise_for_status()
                .json()["acceptedCount"],
                1,
            )
            self.assertEqual(ws.receive_json()["photo"]["disposition"], "accepted")
        self.assertEqual(self.api.post(path + "/frames", files=files).json()["rejectedCount"], 1)
        with self.api.websocket_connect(
            "ws://127.0.0.1:5181" + path + "/guidance", headers={"Origin": self.origin}
        ) as ws:
            next_event = ws.receive_json()
            self.assertGreater(next_event["sequence"], first["sequence"])
            self.assertEqual(next_event["action"], "retake")
        self.assertEqual(self.api.post(API + "/jobs", json={"sessionId": sid}).status_code, 409)
        self.api.patch(path, json={"status": "paused"}).raise_for_status()
        self.assertEqual(self.api.post(path + "/frames", files=files).status_code, 409)

    @unittest.skipUnless(find_spec("python_multipart"), "requires product HTTP extras")
    def test_reconstruction_retry_and_ownership(self):
        from io import BytesIO

        from PIL import Image

        sid = self.api.post(API + "/capture-sessions", json={"dishId": self.dish()}).json()["id"]
        path = API + "/capture-sessions/" + sid
        other = self.client()
        other.post(
            API + "/account/sign-up",
            json=dict(self.credentials, email="other@example.test", name="Other"),
        ).raise_for_status()
        self.assertEqual(other.get(path).status_code, 404)
        for i in range(4):
            image = BytesIO()
            Image.effect_noise((120, 120), 40 + i).save(image, "JPEG")
            files = {"image": ("a.jpg", image.getvalue(), "image/jpeg")}
            self.assertEqual(other.post(path + "/frames", files=files).status_code, 404)
            self.api.post(path + "/frames", files=files).raise_for_status()
        self.api.patch(path, json={"status": "incomplete"}).raise_for_status()

        def failed(folder, level, trial, images):
            trial.update(status="failed", reason="insufficient_linked_views")

        with patch("backend.product_rebuild.run_engine", failed):
            job = self.api.post(API + "/jobs", json={"sessionId": sid}).raise_for_status().json()
            self.assertEqual(self.api.post(API + "/jobs", json={"sessionId": sid}).status_code, 409)
            jobpath = API + "/jobs/" + job["id"]
            self.assertEqual(self.api.get(jobpath).json()["error"]["code"], "photos_not_linked")
            self.assertEqual(other.post(jobpath + "/retry").status_code, 404)
            self.assertEqual(self.api.post(jobpath + "/retry").json()["attempt"], 2)
            self.assertEqual(self.api.post(jobpath + "/retry").status_code, 409)
