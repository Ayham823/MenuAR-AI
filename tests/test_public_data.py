import json
import tempfile
import unittest
import zipfile
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from scripts import public_data as public

FILES = {"a/one.txt": b"one " * 500, "a/two.bin": bytes(range(256)) * 20, "b/three.txt": b"3"}


class PublicDataTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        stream = BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            for number, (name, data) in enumerate(FILES.items()):
                kind = zipfile.ZIP_STORED if number == 1 else zipfile.ZIP_DEFLATED
                archive.writestr(name, data, kind)
            rows = archive.infolist()
        self.remote = {"https://x.test/set.zip": stream.getvalue() + bytes(2000)}
        self.record = {
            "format": public.FORMAT,
            "id": "sample",
            "licence": "CC BY 4.0",
            "files": [
                {
                    "path": row.filename,
                    "size": row.file_size,
                    "sha256": sha256(FILES[row.filename]).hexdigest(),
                    "url": "https://x.test/set.zip",
                    "offset": row.header_offset,
                    "compressed": row.compress_size,
                }
                for row in rows
            ],
        }
        self.calls = 0

    def get(self, url, span=None):
        self.calls += 1
        data = self.remote[url]
        return data[span[0] : span[1] + 1] if span else data

    def test_members_of_a_remote_archive_arrive_in_one_request(self):
        self.assertEqual(public.fetch(self.record, self.root, self.get), 3)
        self.assertEqual(self.calls, 1)
        self.assertEqual({n: (self.root / n).read_bytes() for n in FILES}, FILES)
        self.assertEqual(public.verify(self.record, self.root), [])
        self.assertEqual(public.fetch(self.record, self.root, self.get), 0)

    def test_single_files_and_missing_ones(self):
        self.remote["https://x.test/four"] = b"four"
        self.record["files"].append(
            {
                "path": "four",
                "size": 4,
                "sha256": sha256(b"four").hexdigest(),
                "url": "https://x.test/four",
            }
        )
        self.assertEqual(public.verify(self.record, self.root), [*FILES, "four"])
        public.fetch(self.record, self.root, self.get)
        self.assertEqual((self.root / "four").read_bytes(), b"four")

    def test_changed_bytes_are_refused_and_local_files_are_kept(self):
        self.record["files"][0]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "changed"):
            public.fetch(self.record, self.root, self.get)
        self.assertFalse((self.root / "a/one.txt").exists())
        (self.root / "b").mkdir(exist_ok=True)
        (self.root / "b/three.txt").write_bytes(b"mine")
        with self.assertRaisesRegex(ValueError, "move it away"):
            public.fetch(self.record, self.root, self.get)
        self.assertEqual((self.root / "b/three.txt").read_bytes(), b"mine")

    def test_records_name_a_licence_and_stay_inside_their_folder(self):
        for change in ({"path": "../x"}, {"path": "C:/x"}, {"url": "http://x.test/set.zip"}):
            record = json.loads(json.dumps(self.record))
            record["files"][0].update(change)
            (self.root / "sample.json").write_text(json.dumps(record), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unsafe"):
                public.load("sample", self.root)
        for path in public.RECORDS.glob("*.json"):
            record = public.load(path.stem)
            self.assertTrue(record["use"] and record["home"].startswith("https://"), path.stem)


if __name__ == "__main__":
    unittest.main()
