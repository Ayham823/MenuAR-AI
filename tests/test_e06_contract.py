"""E06 V2: contract, decision freshness and the client of the pinned release."""

import importlib.util
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

E06 = Path(__file__).resolve().parent.parent / "integration" / "e06"
HAS_WEB = all(importlib.util.find_spec(n) for n in ("pydantic", "fastapi", "httpx", "numpy"))
T0 = 1_800_000_000_000


def setUpModule():
    sys.path.insert(0, str(E06))
    unittest.addModuleCleanup(sys.path.remove, str(E06))


def pose(az=10.0, el=40.0, ms=T0, **more):
    import contract

    if az is None:
        return contract.CameraPose(
            knowledge="unknown", measurementSource="none", timestamp=ms, reason="sheet_not_visible"
        )
    values = dict(
        knowledge="measured", measurementSource="marker", coordinateFrame="sheet_z_up_mm",
        position=(300, 50, 250), orientation=((1, 0, 0), (0, 1, 0), (0, 0, 1)),
        captureCentre=(0, 0, 0), azimuth=az, elevation=el, distance=400, timestamp=ms,
        calibrationId="c1",
    )  # fmt: skip
    return contract.CameraPose(**values | more)


def observation(places, revision=None, limits=None, session="s1"):
    import contract

    captures = [
        contract.Capture(captureId=f"p{i}", sha256=f"{i:064x}", pose=pose(*place))
        for i, place in enumerate(places)
    ]
    n = len(places) if revision is None else revision
    return contract.Observation(
        sessionId=session, observationId=f"o{n}", stateRevision=n, timestamp=T0,
        capturesSha256=contract.captures_sha256(c.sha256 for c in captures), cameraPose=pose(),
        calibration=contract.Calibration(
            calibrationId="c1", imageSize=(720, 1280), fx=900, fy=900, cx=360, cy=640,
            lensKnowledge="measured", layoutKnowledge="estimated", createdAt=T0,
        ),
        physicalConstraints=limits, acceptedCaptures=captures,
        operationalStatus=contract.OperationalStatus(
            status="CAPTURING", mode="GUIDED_MANUAL", tracking="MARKER_BASED",
            acceptedCount=n, rejectedCount=0,
        ),
    )  # fmt: skip


def decision(seen, ident="d1", **more):
    import contract

    values = dict(
        sessionId=seen.sessionId, decisionId=ident, observationId=seen.observationId,
        stateRevision=seen.stateRevision, capturesSha256=seen.capturesSha256, calibrationId="c1",
        provider="test-fixture", researchVersion="v1", strategy="support",
        action="MOVE_TO_TARGET", issuedAt=T0, validUntil=T0 + 1000,
        targetPose=dict(coordinateFrame="sheet_z_up_mm", azimuth=90, elevation=30),
    )  # fmt: skip
    return contract.Decision(**values | more)


def now(seen, **more):
    from execution import Now

    values = dict(
        sessionId=seen.sessionId, stateRevision=seen.stateRevision,
        capturesSha256=seen.capturesSha256, status="CAPTURING", researchVersion="v1",
        calibrationId="c1", constraints=seen.physicalConstraints,
    )  # fmt: skip
    return Now(**values | more)


@unittest.skipUnless(HAS_WEB, "product environment")
class ContractTest(unittest.TestCase):
    def test_schema_file_is_current(self):
        import contract

        self.assertEqual((E06 / "contract.schema.json").read_text("utf-8"), contract.schema())

    def test_unknown_stays_unknown(self):
        with self.assertRaises(ValueError):
            pose(knowledge="unknown", reason="lost")
        with self.assertRaises(ValueError):
            pose(distance=None)
        with self.assertRaises(ValueError):
            pose(knowledge="reconstructed")  # a marker pose is not a built one
        with self.assertRaises(ValueError):
            pose(az=360)

    def test_cut_off_food_is_no_complete_view(self):
        from contract import FrameQuality

        with self.assertRaises(ValueError):
            FrameQuality(imageId="a", clipping=True, accepted=True, processingTime=1)
        FrameQuality(
            imageId="a", clipping=True, captureType="close_up", accepted=True, processingTime=1
        )
        with self.assertRaises(ValueError):
            FrameQuality(imageId="a", accepted=False, processingTime=1)

    def test_stop_and_move_are_whole(self):
        seen = observation([(0, 30)])
        with self.assertRaises(ValueError):
            decision(seen, targetPose=None)
        with self.assertRaises(ValueError):
            decision(seen, action="STOP", targetPose=None)
        decision(seen, action="STOP", targetPose=None, stoppingReason="fixture")


@unittest.skipUnless(HAS_WEB, "product environment")
class FreshnessTest(unittest.TestCase):
    def begin(self, limits=None, **more):
        from execution import Execution

        seen = observation([(0, 30)], limits=limits)
        run = Execution("s1")
        run.request(seen.observationId, T0)
        return run, seen, run.receive(decision(seen, **more), now(seen), T0 + 1, "sheet_z_up_mm")

    def states(self, run):
        return [e.state for e in run.events]

    def test_whole_way_and_one_photo_only(self):
        run, seen, active = self.begin()
        self.assertTrue(active)
        for az in (20, 50, 80):  # walking to the target does not end it
            self.assertEqual(run.look(pose(az), False, now(seen), T0 + 5), "ACTIVE")
        self.assertFalse(run.executed("d1", "p9", pose(80), now(seen), T0 + 5))
        self.assertEqual(run.look(pose(90, 30), True, now(seen), T0 + 9), "REACHED")
        self.assertTrue(run.executed("d1", "p1", pose(90, 30), now(seen), T0 + 10))
        self.assertFalse(run.executed("d1", "p2", pose(90, 30), now(seen), T0 + 11))
        run.acknowledged(T0 + 12)
        self.assertEqual(
            self.states(run),
            "REQUESTED RECEIVED VALIDATED ACTIVE REACHED EXECUTED ACKNOWLEDGED".split(),
        )

    def test_refused_answers(self):
        import contract

        low = contract.PhysicalConstraints(
            coordinateFrame="sheet_z_up_mm", elevationLimits=dict(low=35, high=90), timestamp=T0
        )
        far = dict(coordinateFrame="display_z_up", azimuth=90, elevation=30)
        for reason, state, limits, more in (
            ("other_session", "REJECTED", None, dict(sessionId="s2")),
            ("other_research_version", "REJECTED", None, dict(researchVersion="v2")),
            ("photos_changed", "SUPERSEDED", None, dict(stateRevision=7)),
            ("calibration_changed", "SUPERSEDED", None, dict(calibrationId="c0")),
            ("too_old", "EXPIRED", None, dict(issuedAt=T0 - 9, validUntil=T0)),
            ("other_coordinate_frame", "REJECTED", None, dict(targetPose=far)),
            ("elevation_out_of_reach", "REJECTED", low, {}),
        ):
            with self.subTest(reason):
                run, _, active = self.begin(limits, **more)
                self.assertFalse(active)
                self.assertEqual((run.events[-1].state, run.events[-1].reason), (state, reason))

    def test_late_and_repeated_answers_change_nothing(self):
        run, seen, _ = self.begin()
        later = observation([(0, 30), (90, 30)])
        run.request(later.observationId, T0 + 20)
        before = list(run.events)
        self.assertFalse(run.receive(decision(seen, "d2"), now(later), T0 + 21))
        again = decision(later, "d1")
        self.assertFalse(run.receive(again, now(later), T0 + 21))
        self.assertEqual(run.events, before)
        self.assertTrue(run.receive(decision(later, "d3"), now(later), T0 + 22))

    def test_lost_tracking_stops_the_shutter_and_recovers(self):
        run, seen, _ = self.begin()
        run.look(pose(90, 30), True, now(seen), T0 + 2)
        self.assertEqual(run.look(pose(None), False, now(seen), T0 + 3), "TRACKING_LOST")
        self.assertFalse(run.may_capture(now(seen), T0 + 3, None))
        self.assertEqual(run.look(pose(90, 30), True, now(seen), T0 + 4), "REACHED")
        self.assertTrue(run.may_capture(now(seen), T0 + 5, "sheet_z_up_mm"))
        self.assertFalse(run.may_capture(now(seen), T0 + 1000, "sheet_z_up_mm"))
        self.assertEqual(run.look(pose(90, 30), True, now(seen), T0 + 1000), "EXPIRED")

    def test_pause_cancel_and_other_photos_end_it(self):
        for more, state in (
            (dict(status="CAPTURE_PAUSED"), "CANCELLED"),
            (dict(status="USER_CANCELLED"), "CANCELLED"),
            (dict(stateRevision=2), "SUPERSEDED"),
        ):
            run, seen, _ = self.begin()
            run.end(now(seen, **more), T0 + 2)
            self.assertEqual(run.state, state)
            self.assertFalse(run.may_capture(now(seen), T0 + 3, None))

    def test_provider_down(self):
        from execution import Execution

        run = Execution("s1")
        run.request("o1", T0)
        self.assertFalse(run.unavailable("o0", T0, "late"))
        self.assertTrue(run.unavailable("o1", T0 + 1, "provider_unreachable"))
        self.assertEqual(run.state, "PROVIDER_UNAVAILABLE")


class BoundaryTest(unittest.TestCase):
    def test_only_the_bridge_loads_research_code(self):
        """Product code reaches the research release through the bridge process and nowhere else."""
        import re
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        loads = re.compile(r"^\s*(?:from|import)\s+(?:fa_monbv|research)\b", re.MULTILINE)
        files = [*(root / "integration").rglob("*.py"), *(root / "backend").glob("product_*.py")]
        files += (root / "ai").glob("*.py")
        found = {f.name for f in files if loads.search(f.read_text(encoding="utf-8"))}
        self.assertEqual(found, {"bridge.py"})


@unittest.skipUnless(HAS_WEB, "product environment")
class PinnedReleaseTest(unittest.TestCase):
    """Against the real published planner, without the network."""

    @classmethod
    def setUpClass(cls):
        import subprocess

        import bridge

        if subprocess.run(
            ["git", "cat-file", "-e", bridge.PIN], cwd=bridge.ROOT, capture_output=True
        ).returncode:
            raise unittest.SkipTest("pinned commit not in this checkout")
        (bridge.ROOT / ".local").mkdir(exist_ok=True)
        switch = patch.dict(os.environ, MENUAR_E06="1")
        switch.start()
        cls.addClassCleanup(switch.stop)
        from fastapi.testclient import TestClient

        client = TestClient(bridge.create_app(), base_url="http://127.0.0.1")
        cls.pin = bridge.PIN
        cls.grid = bridge.published_views()

        def call(method, path, body=None):
            answer = client.request(method, path, json=body)
            if answer.status_code != 200:
                raise AssertionError(answer.text)
            return answer.json()

        cls.call = staticmethod(call)

    def provider(self, call=None):
        from provider import PinnedRelease

        return PinnedRelease(self.pin, call or self.call, clock=lambda: T0)

    def test_every_target_is_a_published_view(self):
        p = self.provider()
        p.submit_observation(observation([(12.5, 41.0), (80.0, 33.0)]))
        published = {(v["az"], v["el"]) for v in self.grid}
        for strategy in p.capabilities().strategies:
            d = p.request_decision("s1", strategy)
            self.assertIn((d.targetPose.azimuth, d.targetPose.elevation), published)
            self.assertEqual(d.researchVersion, self.pin)
            self.assertIsNone(d.coverageEstimate)
            self.assertIsNone(d.expectedGain)
        self.assertIn("Shape equals Support", d.explanation)

    def test_unreachable_targets_go_back_to_research(self):
        from contract import PhysicalConstraints

        limits = PhysicalConstraints(
            coordinateFrame="sheet_z_up_mm", elevationLimits=dict(low=22, high=90), timestamp=T0
        )
        p = self.provider()
        p.submit_observation(observation([(0.5, 41.0)], limits=limits))
        d = p.request_decision("s1", "mad")
        self.assertGreaterEqual(d.targetPose.elevation, 22)
        refused = p.sessions["s1"]["refused"]
        self.assertTrue(refused and set(refused.values()) == {"elevation_out_of_reach"})
        other = p.request_updated_decision("s1", d, "obstacle")
        self.assertNotEqual(other.targetId, d.targetId)

    def test_no_position_no_decision(self):
        from provider import Unavailable

        p = self.provider()
        p.submit_observation(observation([(None,)]))
        with self.assertRaisesRegex(Unavailable, "no_photo_with_position"):
            p.request_decision("s1", "support")
        with self.assertRaisesRegex(Unavailable, "strategy_not_published"):
            p.request_decision("s1", "hybrid")
        with patch.dict(os.environ, MENUAR_E06="0"), self.assertRaisesRegex(Unavailable, "disab"):
            self.provider().capabilities()

    def test_retry_then_unreachable(self):
        from provider import Unavailable

        calls = []

        def down(*request):
            calls.append(request)
            raise Unavailable("provider_unreachable")

        with self.assertRaises(Unavailable):
            self.provider(down).version()
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
