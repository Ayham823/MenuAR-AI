"""Structural checks for actual authored GLB bytes at the engine boundary."""

import json
import unittest
from struct import pack

from backend.artifact_formats import glb_envelope, validate_embedded_mesh


def glb(document, binary=b""):
    data = json.dumps(document).encode()
    data += b" " * (-len(data) % 4)
    chunks = pack("<I4s", len(data), b"JSON") + data
    if binary:
        chunks += pack("<I4s", len(binary), b"BIN\x00") + binary
    return pack("<4sII", b"glTF", 2, len(chunks) + 12) + chunks


class EmbeddedMeshTests(unittest.TestCase):
    def setUp(self):
        self.document = {
            "asset": {"version": "2.0"},
            "buffers": [{"byteLength": 36}],
            "bufferViews": [{"buffer": 0, "byteLength": 36}],
            "accessors": [{"bufferView": 0, "componentType": 5126, "type": "VEC3", "count": 3}],
            "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
        }
        self.vertices = pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0)

    def test_accepts_bounded_embedded_mesh(self):
        payload = glb(self.document, self.vertices)
        self.assertEqual(glb_envelope(payload)[1], 36)
        validate_embedded_mesh(payload)

    def test_rejects_json_only_envelope_truncation_and_out_of_range_positions(self):
        json_only = glb(self.document)
        self.assertEqual(glb_envelope(json_only)[1], 0)
        with self.assertRaisesRegex(ValueError, "embedded binary"):
            validate_embedded_mesh(json_only)
        with self.assertRaisesRegex(ValueError, "header"):
            validate_embedded_mesh(glb(self.document, self.vertices)[:-1])
        self.document["accessors"][0]["count"] = 4
        with self.assertRaisesRegex(ValueError, "exceeds buffer view"):
            validate_embedded_mesh(glb(self.document, self.vertices))

    def test_rejects_external_resources(self):
        self.document["images"] = [{"uri": "texture.png"}]
        with self.assertRaisesRegex(ValueError, "embedded buffer views"):
            validate_embedded_mesh(glb(self.document, self.vertices))
        self.document["buffers"][0]["uri"] = "mesh.bin"
        with self.assertRaisesRegex(ValueError, "embedded binary"):
            validate_embedded_mesh(glb(self.document, self.vertices))
