"""Replaceable inference interface and a deliberately fixed development GLB."""
import json
from pathlib import Path
import struct
import time
from typing import Protocol


class Provider(Protocol):
    def generate(self, input_path: Path, output_dir: Path, config_path: Path | None = None) -> dict: ...


class MockProvider:
    name = 'mock'

    def generate(self, input_path: Path, output_dir: Path, config_path: Path | None = None) -> dict:
        started = time.monotonic()
        if not input_path.is_file():
            raise FileNotFoundError("input image missing")
        output_dir.mkdir(parents=True, exist_ok=True)
        # Fixed cube, not a reconstruction of the uploaded image.
        positions = [-.5,-.5,-.5, .5,-.5,-.5, .5,.5,-.5, -.5,.5,-.5,
                     -.5,-.5,.5, .5,-.5,.5, .5,.5,.5, -.5,.5,.5]
        indices = [0,2,1,0,3,2,4,5,6,4,6,7,0,1,5,0,5,4,
                   3,7,6,3,6,2,1,2,6,1,6,5,0,4,7,0,7,3]
        binary = struct.pack('<24f', *positions) + struct.pack('<36H', *indices)
        model = {
            'asset': {'version': '2.0', 'generator': 'MenuAR development mock: fixed cube'},
            'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'mesh': 0}],
            'meshes': [{'primitives': [{'attributes': {'POSITION': 0}, 'indices': 1, 'material': 0}]}],
            'materials': [{'pbrMetallicRoughness': {'baseColorFactor': [.95,.45,.1,1]},
                           'doubleSided': True, 'extensions': {'KHR_materials_unlit': {}}}],
            'extensionsUsed': ['KHR_materials_unlit'],
            'buffers': [{'byteLength': len(binary)}],
            'bufferViews': [{'buffer': 0, 'byteOffset': 0, 'byteLength': 96, 'target': 34962},
                            {'buffer': 0, 'byteOffset': 96, 'byteLength': 72, 'target': 34963}],
            'accessors': [{'bufferView': 0, 'componentType': 5126, 'count': 8, 'type': 'VEC3',
                           'min': [-.5,-.5,-.5], 'max': [.5,.5,.5]},
                          {'bufferView': 1, 'componentType': 5123, 'count': 36, 'type': 'SCALAR'}],
        }
        encoded = json.dumps(model, separators=(',', ':')).encode()
        encoded += b' ' * (-len(encoded) % 4)
        glb = (struct.pack('<4sII', b'glTF', 2, 12+8+len(encoded)+8+len(binary))
               + struct.pack('<I4s', len(encoded), b'JSON') + encoded
               + struct.pack('<I4s', len(binary), b'BIN\0') + binary)
        temporary = output_dir / 'model.glb.tmp'
        temporary.write_bytes(glb)
        temporary.replace(output_dir / 'model.glb')
        result = dict(schema_version='0.1', status='succeeded', model_path='model.glb',
                      elapsed_seconds=time.monotonic()-started, provider='mock', error=None)
        (output_dir / 'result.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
        return result
