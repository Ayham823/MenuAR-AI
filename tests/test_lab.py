"""The AI Playground page arranges recorded trials and never hides or changes one."""

import re
import unittest
from unittest.mock import patch
from uuid import uuid4

import test_stage07

from backend.playground import MASK, PROFILE
from frontend import lab
from frontend.evolution import local_trials

SPARSE = "colmap-sparse-v1"


class Trials:
    """Recorded trials without the runner, its folder or any photo."""

    current = None

    def __init__(self, records, read_only=False):
        self.records, self.read_only = records, read_only

    def history(self):
        return iter(self.records)

    def entries(self):
        return []


def record(trials, dish="Burger", photos=2):
    ident = uuid4().hex
    for level, trial in trials.items():
        if trial["status"] == "succeeded":
            trial["model"] = f"trial-{ident}-{level}"
    return {
        "id": ident,
        "created": "2026-12-20T10:00:00+00:00",
        "dish": dish,
        "photos": [{"name": f"{i}.jpg"} for i in range(photos)],
        "environment": {},
        "trials": trials,
    }


def failed(reason="no_registered_model"):
    return {"status": "failed", "reason": reason, "seconds": 3.25, "metrics": {}, "model": None}


def made(**metrics):
    return {"status": "succeeded", "reason": None, "seconds": 61.5, "metrics": metrics}


class PlaygroundPageTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_stage07.WorkspaceTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()

    def show(self, records=None, address="", read_only=False):
        if records is not None:
            self.fixture.app.state.playground = Trials(records, read_only)
        response = self.fixture.client.get(lab.ADDRESS + address)
        self.assertEqual(response.status_code, 200)
        self.assertIn("default-src 'none'", response.headers["Content-Security-Policy"])
        self.assertEqual(response.text.count('aria-current="page"'), 1)
        return response.text

    def test_page_without_the_runner_keeps_the_shared_frame(self):
        page = self.show()
        self.assertIn("The Playground is not running", page)
        self.assertIn('id="workspace-nav"', page)
        self.assertNotIn("playground.js", page)
        self.assertIn("No local trials yet", self.show([]))

    def test_history_is_cut_into_pages_that_together_hold_every_run(self):
        records = [record({SPARSE: failed()}) for _ in range(lab.RUNS_PER_PAGE + 2)]
        first, second = self.show(records), self.show(records, "?page=2")
        found = re.findall(r'id="run-([0-9a-f]{32})"', first + second)
        self.assertEqual(found, [item["id"] for item in records])
        self.assertIn(f"{len(records)} of {len(records)} runs", first)
        self.assertIn('href="/ai/playground/runs?page=2#history"', first)
        self.assertEqual(self.show(records, "?page=999"), second)
        for value in ("0", "-1", "x", "1" * 40):
            self.assertEqual(self.show(records, f"?page={value}"), first)
        # Only one run of a page starts open, so the photos of the others are not fetched.
        self.assertEqual((first.count('<details class="run-card"'), first.count('" open>')), (6, 1))
        self.assertEqual(first.count("<img "), first.count('<img loading="lazy"'))

    def test_link_to_one_run_opens_the_page_that_holds_it(self):
        records = [record({SPARSE: failed()}) for _ in range(lab.RUNS_PER_PAGE + 3)]
        last = records[-1]["id"]
        page = self.show(records, f"?run={last}")
        self.assertIn(f'id="run-{last}" open>', page)
        self.assertEqual(page.count('" open>'), 1)
        self.assertIn("Page 2 of 2", page)
        self.assertIn("Page 1 of 2", self.show(records, f"?run={uuid4().hex}"))

    def test_filters_combine_and_ignore_unknown_values(self):
        replica = record({PROFILE: made(triangles=3072) | {"options": {"source": "NU FOOD 1"}}})
        upload = record(
            {SPARSE: made(registered=9, points=800), MASK: failed("mask_error")}, "Upload"
        )
        burger = record({SPARSE: failed()})
        records = [replica, upload, burger]

        def runs(address):
            return re.findall(r'id="run-([0-9a-f]{32})"', self.show(records, address))

        self.assertEqual(runs("?photos=replica"), [replica["id"]])
        self.assertEqual(runs("?photos=upload"), [upload["id"]])
        self.assertEqual(runs(f"?version={SPARSE}"), [upload["id"], burger["id"]])
        self.assertEqual(runs(f"?version={SPARSE}&outcome=failed"), [burger["id"]])
        self.assertEqual(runs(f"?version={MASK}&outcome=succeeded"), [])
        self.assertIn(
            "Every recorded run is still kept.",
            self.show(records, f"?version={MASK}&outcome=succeeded"),
        )
        page = self.show(records, "?version=%3Cscript%3E&outcome=%22x&photos=other")
        self.assertIn("3 of 3 runs", page)
        self.assertNotIn("<script>", page)

    def test_failed_and_successful_trials_use_the_same_rows(self):
        item = record(
            {SPARSE: made(registered=9, points=800), MASK: failed(), PROFILE: failed("<odd>")}
        )
        page = self.show([item])
        rows = re.findall(r'<tr role="row"><th scope=\'row\'>.*?</tr>', page)
        self.assertEqual(len(rows), 3)
        self.assertIn("Succeeded", rows[0])
        self.assertIn("Points <b>800</b>", rows[0])
        self.assertIn(f'href="/ai/3d-ar?model=trial-{item["id"]}-{SPARSE}"', rows[0])
        self.assertIn("Camera poses could not be recovered", rows[1])
        self.assertIn("No 3D result", rows[1])
        self.assertIn("&lt;odd&gt;", rows[2])
        self.assertNotIn("Compare the first two in 3D", page)
        both = self.show([record({SPARSE: made(), MASK: made()})])
        self.assertIn("Compare the first two in 3D", both)

    def test_read_only_workspace_shows_trials_without_controls(self):
        page = self.show([record({SPARSE: made(points=800)})], read_only=True)
        self.assertIn("read-only Docker workspace", page)
        self.assertIn("Open in 3D", page)
        for control in ('id="burger"', 'id="compare"', "data-share", 'type="file"'):
            self.assertNotIn(control, page)

    def test_an_expired_share_is_closed_when_a_page_sees_it(self):
        class Share:
            def expired(self):
                return True

        state = self.fixture.app.state
        for address in ("", None):
            state.trial_share = Share()
            with patch.object(lab, "stop") as stop:
                if address is None:
                    self.fixture.client.get("/ai/3d-ar")
                else:
                    self.show([record({SPARSE: made()})])
            stop.assert_called_once_with(state)
        state.trial_share = None

    def test_evolution_counts_trials_and_shows_their_3d_results(self):
        records = [record({SPARSE: failed(), MASK: made()}), record({SPARSE: made()}, "Upload")]
        found = local_trials(Trials(records))
        self.assertEqual(found[SPARSE].ended, {"failed": 1, "succeeded": 1})
        self.assertEqual(found[MASK].ended, {"succeeded": 1})
        self.assertEqual(local_trials(None), {})

        client = self.fixture.client
        self.assertNotIn("model-viewer.js", client.get("/ai/evolution").text)
        self.fixture.app.state.playground = Trials(records)
        page = client.get("/ai/evolution").text
        self.assertIn("model-viewer.js", page)
        version = page.split(f'id="version-{SPARSE}"')[1].split("</details>")[0]
        model = records[1]["trials"][SPARSE]["model"]
        self.assertIn(f'data-model="{model}"', version)
        self.assertIn("Trial of 2026-12-20 · Upload", version)
        self.assertIn(f'href="/ai/3d-ar?model={model}"', version)
        self.assertEqual(version.count("data-model="), 1)


if __name__ == "__main__":
    unittest.main()
