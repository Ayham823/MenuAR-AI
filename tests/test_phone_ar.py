import json
import struct
import unittest
import zipfile
from hashlib import sha256
from http.client import HTTPConnection
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from ai.ar_model import (
    DISPLAY_WIDTH_M,
    glb,
    normalize,
    points_mesh,
    read_ply,
    usda,
    usdz,
    usdz_data_offset,
)
from frontend.catalog import Platform, pages
from frontend.views import render_page
from scripts import phone_ar
from scripts.levels import load

PLY = (
    "ply\nformat ascii 1.0\nelement vertex 5\nproperty float x\nproperty float y\n"
    "property float z\nproperty uchar red\nproperty uchar green\nproperty uchar blue\n"
    "end_header\n0 0 0 255 0 0\n2 0 0 0 255 0\n0 1 0 0 0 255\n0 0 3 250 250 250\n"
    "1 1 1 10 10 10\n"
).encode("ascii")


def package(directory: Path, **overrides) -> dict:
    source = directory / "cloud.ply"
    source.write_bytes(PLY)
    options = {
        "ident": "test-cloud",
        "title": "Test cloud",
        "data_class": "mock",
        "representation": "sparse_points",
        "source": "unit test",
        "note": "Authored test points, not food.",
        "keep": 1.0,
    } | overrides
    return phone_ar.package(source, directory / "models", **options)


class ArModelTest(unittest.TestCase):
    def test_reads_windows_colmap_binary_ply(self):
        header = (
            "ply\r\nformat binary_little_endian 1.0\r\nelement vertex 1\r\n"
            "property float x\r\nproperty float y\r\nproperty float z\r\n"
            "property uchar red\r\nproperty uchar green\r\nproperty uchar blue\r\nend_header\r\n"
        ).encode("ascii")
        payload = struct.pack("<fffBBB", 1.5, -2.0, 3.25, 13, 10, 200)
        self.assertEqual(read_ply(header + payload), ([(1.5, -2.0, 3.25)], [(13, 10, 200)]))

    def test_ply_points_become_valid_glb(self):
        points, colors = read_ply(PLY)
        self.assertEqual(len(points), 5)
        self.assertEqual(colors[0], (255, 0, 0))
        mesh, scale = normalize(points_mesh(points, colors))
        self.assertEqual(scale["status"], "display_only")
        self.assertAlmostEqual(max(scale["extent_m"][0], scale["extent_m"][2]), DISPLAY_WIDTH_M, 4)
        self.assertAlmostEqual(min(point[1] for point in mesh.positions), 0, 6)
        data = glb(mesh)
        magic, version, total = struct.unpack_from("<4sII", data)
        self.assertEqual((magic, version, total), (b"glTF", 2, len(data)))
        length, kind = struct.unpack_from("<I4s", data, 12)
        self.assertEqual(kind, b"JSON")
        document = json.loads(data[20 : 20 + length])
        self.assertEqual(document["accessors"][0]["count"], 30)
        self.assertEqual(document["accessors"][2]["count"], 5 * 8 * 3)
        self.assertEqual(len(data) % 4, 0)

    def test_usdz_is_aligned_uncompressed_and_partitioned(self):
        points, colors = read_ply(PLY)
        mesh, _ = normalize(points_mesh(points, colors))
        package = usdz(mesh)
        self.assertEqual(usdz_data_offset(package) % 64, 0)
        with zipfile.ZipFile(BytesIO(package)) as archive:
            (info,) = archive.infolist()
            self.assertEqual(info.compress_type, zipfile.ZIP_STORED)
            self.assertEqual(archive.read(info).decode(), usda(mesh))
        text = usda(mesh)
        self.assertIn('upAxis = "Y"', text)
        self.assertIn('familyType = "partition"', text)
        self.assertEqual(text.count('def Material "'), text.count('def GeomSubset "'))

    def test_metric_scale_is_explicit(self):
        points, colors = read_ply(PLY)
        _, scale = normalize(points_mesh(points, colors), metric_scale=0.01)
        self.assertEqual(scale["status"], "metric")
        with self.assertRaises(ValueError):
            normalize(points_mesh(points, colors), metric_scale=0)


class PhoneShareTest(unittest.TestCase):
    def test_package_records_class_hashes_and_is_immutable(self):
        with TemporaryDirectory() as directory:
            manifest = package(Path(directory))
            self.assertEqual(manifest["class"], "mock")
            self.assertEqual(manifest["scale"]["status"], "display_only")
            self.assertEqual(manifest["input"]["sha256"], sha256(PLY).hexdigest())
            with self.assertRaises(ValueError):
                package(Path(directory))
            with self.assertRaises(ValueError):
                package(Path(directory), ident="other", data_class="verified_food")
            # A delivery may hold other JSON files, some of them plain lists.
            (Path(directory) / "models" / "scores.json").write_text("[1, 2]", "utf-8")
            (entry,) = phone_ar.load_models(Path(directory) / "models")
            self.assertIn("Mock", entry.label)
            (Path(directory) / "models" / "test-cloud.glb").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                phone_ar.load_models(Path(directory) / "models")

    def test_binding_is_loopback_unless_lan_with_private_address(self):
        phone_ar.check_host("127.0.0.1", False)
        phone_ar.check_host("192.168.1.20", True)
        for host, lan in (
            ("192.168.1.20", False),
            ("0.0.0.0", True),
            ("8.8.8.8", True),
            ("::", True),
        ):
            with self.subTest(host=host), self.assertRaises(ValueError):
                phone_ar.check_host(host, lan)

    def test_every_level_has_a_phone_page_and_truthful_model_link(self):
        with TemporaryDirectory() as directory:
            package(Path(directory), level="L05-p03-incremental-study")
            entries = phone_ar.catalog(Path(directory) / "models")
        levels = [entry for entry in entries if entry.kind == "level"]
        self.assertEqual({entry.level for entry in levels}, set(load()))
        linked = [entry for entry in levels if entry.manifest["model"]]
        self.assertEqual([entry.level for entry in linked], ["L05-p03-incremental-study"])
        burger = next(entry for entry in levels if entry.level == "L12-real-food-burger-pilot")
        self.assertIn("لا يوجد نموذج", burger.detail)
        self.assertNotIn("Real reconstruction", burger.label)

    def test_server_requires_token_and_host_and_serves_hashed_files(self):
        with TemporaryDirectory() as directory:
            manifest = package(Path(directory))
            entries = phone_ar.catalog(Path(directory) / "models")
            server, share, _ = phone_ar.start(entries, "127.0.0.1", 0, 5, lan=False)
            try:
                port = server.server_address[1]

                def get(path, host=None, method="GET"):
                    connection = HTTPConnection("127.0.0.1", port, timeout=5)
                    connection.putrequest(method, path, skip_host=True)
                    connection.putheader("Host", host or f"127.0.0.1:{port}")
                    connection.endheaders()
                    response = connection.getresponse()
                    body = response.read()
                    connection.close()
                    return response, body

                prefix = f"/s/{share.token}/"
                response, body = get(prefix)
                self.assertEqual(response.status, 200)
                self.assertEqual(body.count(b"<svg"), len(entries))
                self.assertIn("no-referrer", response.getheader("Referrer-Policy"))
                response, body = get(prefix + "r/test-cloud")
                text = body.decode()
                self.assertIn("نموذج تجريبي وهمي", text)
                self.assertIn('rel="ar"', text)
                self.assertIn("scene-viewer", text)
                self.assertIn("ليس الحجم الحقيقي", text)
                response, body = get(prefix + "m/test-cloud.glb")
                self.assertEqual(response.getheader("Content-Type"), "model/gltf-binary")
                self.assertEqual(sha256(body).hexdigest(), manifest["files"]["glb"]["sha256"])
                response, body = get(prefix + "m/test-cloud.usdz")
                self.assertEqual(response.getheader("Content-Type"), "model/vnd.usdz+zip")
                self.assertEqual(get("/s/wrong-token/")[0].status, 404)
                self.assertEqual(get(prefix + "m/../cloud.ply")[0].status, 404)
                self.assertEqual(get(prefix, host="evil.example:80")[0].status, 403)
                self.assertEqual(get(prefix, method="POST")[0].status, 501)
                share.expires = 0
                self.assertEqual(get(prefix)[0].status, 403)
            finally:
                server.shutdown()
                server.server_close()

    def test_qr_code_scales_whole_instead_of_being_cut(self):
        # A fixed size without a viewBox made the pages show only part of the code.
        for length in (20, 90, 150):
            svg = phone_ar.qr_svg("http://192.168.1.20:8766/" + "a" * length)
            head = svg.split(">", 1)[0]
            self.assertRegex(head, r'viewBox="0 0 \d+ \d+"')
            self.assertNotIn("width=", head)

    def test_evolution_page_shows_a_qr_per_level_when_shared(self):
        research = pages(Platform.RESEARCH)
        plain = render_page(Platform.RESEARCH, research["evolution"], "/ai", "c" * 32)
        self.assertIn("--phone-ar", plain)
        share = phone_ar.Share(phone_ar.catalog(None), "http://192.168.1.20:8766", 5)
        shared = render_page(Platform.RESEARCH, research["evolution"], "/ai", "c" * 32, share)
        self.assertEqual(shared.count('class="phone-qr"'), len(load()))
        self.assertIn(f"http://192.168.1.20:8766/s/{share.token}/r/l12-level", shared)
        # Two levels share the number 15, so each needs an address of its own.
        links = [share.level_qr(ident)[0] for ident in load() if ident.startswith("L15-")]
        self.assertEqual(len(set(links)), 2)


if __name__ == "__main__":
    unittest.main()
