import unittest

from scripts.retention import DELIVERIES, plan


def backup(version, verified=True, unique=False):
    return {
        "version": version,
        "verified_restores": [{"date": version}] if verified else [],
        "unique_evidence": unique,
    }


class RetentionTests(unittest.TestCase):
    def test_keeps_three_newest_verified_and_protects_evidence(self):
        packages = [
            backup("2026-12-01.1", unique=True),
            backup("2026-12-02.1"),
            backup("2026-12-03.1"),
            backup("2026-12-04.1"),
            backup("2026-12-05.1"),
            backup("2026-12-06.1"),
            backup("2026-12-07.1", verified=False),
        ]
        decisions = {d["version"]: d for d in plan(packages)}
        self.assertEqual(
            [v for v, d in decisions.items() if d["action"] == "candidate"],
            ["2026-12-03.1", "2026-12-02.1"],
        )
        self.assertEqual(decisions["2026-12-07.1"]["reason"], "no verified restore receipt yet")
        self.assertEqual(decisions["2026-12-01.1"]["reason"], "unique research evidence")

    def test_nothing_is_a_candidate_without_enough_verified_backups(self):
        decisions = plan([backup("a"), backup("b"), backup("c", verified=False)])
        self.assertTrue(all(d["action"] == "keep" for d in decisions))

    def test_committed_inventory_keeps_current_delivery(self):
        import json

        packages = json.loads(DELIVERIES.read_text("utf-8"))["deliveries"]
        self.assertTrue(all(d["action"] == "keep" for d in plan(packages)))


if __name__ == "__main__":
    unittest.main()
