"""Keep the checked-in Nutrition5k evidence internally consistent without network access."""

import json
import unittest
from hashlib import sha256
from pathlib import Path

from training.external_media import _nutrition
from training.records import ResearchError

SHORTLIST = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "05-datasets"
    / "stage-14"
    / "NUTRITION5K-TRAIN-SHORTLIST.json"
)


class ShortlistEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.record = json.loads(SHORTLIST.read_bytes())
        self.scans = self.record["candidate_scans"]

    def test_both_pinned_train_indexes_cover_these_exact_unique_candidates(self):
        candidates = [scan["scan_id"] for scan in self.scans]
        self.assertEqual(len(candidates), 12)
        self.assertEqual(candidates, sorted(set(candidates)))
        checked_ids = "".join(scan + "\n" for scan in candidates).encode("ascii")
        self.assertEqual(
            sha256(checked_ids).hexdigest(),
            "6dab9b182283d40bf33c84b5b1cc85dda46811b79b4122f5ba5b5b0ecf3470a5",
        )
        pins = {
            "depth_train_ids.txt": (
                "1623822481330817",
                "d9702b71ade32b012fcb272f1f58b1d19178acd4536eccc651857760eab4bc30",
            ),
            "rgb_train_ids.txt": (
                "1623822481294985",
                "efd34a682b5483b01e6bd0a7c1267efec28440a8194985f9d3817d8ebc8169bd",
            ),
        }
        self.assertEqual(set(self.record["publisher_train_index_evidence"]), pins.keys())
        for label, index in self.record["publisher_train_index_evidence"].items():
            with self.subTest(index=label):
                self.assertEqual((index["generation"], index["sha256"]), pins[label])
                self.assertEqual(index["candidate_members"], candidates)
        self.assertTrue(all(scan["both_publisher_train_indexes_verified"] for scan in self.scans))

    def test_candidate_objects_are_unique_and_match_scans_and_total_bytes(self):
        names = set()
        total = 0
        for scan in self.scans:
            objects = scan["objects"]
            self.assertCountEqual(["rgb", "depth"], [obj["role"] for obj in objects])
            for obj in objects:
                leaf = {"rgb": "rgb.png", "depth": "depth_raw.png"}[obj["role"]]
                self.assertEqual(
                    obj["name"],
                    f"nutrition5k_dataset/imagery/realsense_overhead/{scan['scan_id']}/{leaf}",
                )
                self.assertNotIn(obj["name"], names)
                self.assertRegex(obj["generation"], r"^\d{15,25}$")
                self.assertGreater(obj["size_bytes"], 0)
                self.assertIsNone(obj["local_sha256"])
                names.add(obj["name"])
                total += obj["size_bytes"]
        self.assertEqual(len(names), 24)
        self.assertEqual(total, self.record["candidate_total_bytes"])
        self.assertEqual(total, 6_441_788)
        self.assertIsNone(self.record["authorized_operation"])
        self.assertEqual(self.record["verified_independent_physical_plates"], 0)

    def test_metadata_and_exploratory_selection_are_bound_to_the_same_shortlist(self):
        csv_pins = {
            row["name"]: (row["generation"], row["verified_payload_sha256"])
            for row in self.record["publisher_companion_csv_catalogue"]
        }
        rows = self.record["verified_metadata_rows_by_scan"]
        scan_ids = {scan["scan_id"] for scan in self.scans}
        self.assertEqual(set(rows), scan_ids)
        for row in rows.values():
            self.assertEqual(
                csv_pins[row["publisher_csv_name"]],
                (row["publisher_csv_generation"], row["publisher_csv_sha256"]),
            )
            self.assertRegex(row["line_sha256"], r"^[a-f0-9]{64}$")
            self.assertTrue(row["adapter_validated"])
            self.assertEqual(row["leading_columns"], 6)
        proposal = self.record["exploratory_proposal"]
        picked = set(proposal["scan_ids"])
        self.assertEqual(len(picked), len(proposal["scan_ids"]))
        self.assertTrue(picked <= scan_ids)
        objects = [
            obj for scan in self.scans if scan["scan_id"] in picked for obj in scan["objects"]
        ]
        self.assertEqual(len(objects), proposal["object_count"])
        self.assertEqual(
            sum(obj["size_bytes"] for obj in objects), proposal["maximum_transfer_bytes"]
        )
        self.assertFalse(proposal["canonical_admission_proposed"])


class PublishedMetadataLayoutTests(unittest.TestCase):
    def test_count_free_publisher_row_and_existing_counted_row_normalize_equally(self):
        head = b"dish_0000000000,300,200,7,22,2,"
        tail = (
            b"ingr_0000000001,authored item,100,150,3,11,1,"
            b"ingr_0000000002,other authored item,100,150,4,11,1\n"
        )
        publisher_shape = _nutrition(head + tail, "dish_0000000000")
        counted = _nutrition(head + b"2," + tail, "dish_0000000000")
        self.assertEqual(publisher_shape, counted)
        self.assertEqual(len(publisher_shape["ingredients"]), 2)

    def test_count_free_rows_reject_partial_ingredient_and_bad_first_identifier(self):
        head = b"dish_0000000000,300,200,7,22,2,"
        for malformed in (
            b"ingr_0000000001,authored item,100,150,7,22\n",
            b"unsupported,authored item\n",
        ):
            with (
                self.subTest(row=malformed),
                self.assertRaisesRegex(ResearchError, "nutrition5k_ingredient_count"),
            ):
                _nutrition(head + malformed, "dish_0000000000")
