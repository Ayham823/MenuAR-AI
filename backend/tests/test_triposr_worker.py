"""Exercise the production worker boundary without loading model weights in CI."""

from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from backend.app.dish_store import DishStore
from backend.app.glb import MAX_MODEL_BYTES, validate_glb
from backend.app.mock_provider import MockProvider
from backend.app.triposr_provider import TripoSRProvider
from backend.app.worker import process_one


RUNNER = '''
import argparse
import json
from pathlib import Path
import shutil
import time

parser = argparse.ArgumentParser()
for name in ('source', 'weights', 'dino-config', 'input', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
args = parser.parse_args()
assert args.input.read_bytes() == b'input fixture'
mode = args.weights.joinpath('mode').read_text()
if mode == 'timeout':
    time.sleep(10)
elif mode == 'exit':
    raise SystemExit(3)
args.output.mkdir()
if mode == 'invalid_glb':
    args.output.joinpath('model.glb').write_bytes(b'invalid')
else:
    shutil.copyfile(args.weights / 'reference.glb', args.output / 'model.glb')
result = dict(schema_version='0.1', provider='mock' if mode == 'wrong_provider' else 'triposr',
              status='succeeded', model_path='model.glb')
args.output.joinpath('result.json').write_text(json.dumps(result))
'''


class TripoSRWorkerTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.assets = self.root / 'assets'
        self.runtime = self.root / 'runtime'
        self.weights = self.assets / 'weights'
        for file in ('TripoSR/tsr/system.py', 'weights/model.ckpt', 'weights/config.yaml', 'weights/dino-config.json'):
            fixture = self.assets / file
            fixture.parent.mkdir(parents=True, exist_ok=True)
            fixture.touch()
        module = self.runtime / 'ai/triposr_cpu.py'
        module.parent.mkdir(parents=True)
        module.write_text(RUNNER, encoding='utf-8')
        image = self.root / 'fixture.png'
        image.write_bytes(b'input fixture')
        generated = self.root / 'mock'
        MockProvider().generate(image, generated)
        self.glb = (generated / 'model.glb').read_bytes()
        (self.weights / 'reference.glb').write_bytes(self.glb)
        self.store = DishStore(self.root / 'data')
        self.owner = self.store.create_owner('Demo owner')['id']

    def queue(self, mode, *, plate_diameter_cm=None):
        (self.weights / 'mode').write_text(mode, encoding='utf-8')
        dish = self.store.create_dish(self.owner, 'Test dish', '')
        job_id = str(uuid4())
        folder = self.store.root / job_id
        folder.mkdir()
        (folder / 'input.png').write_bytes(b'input fixture')
        self.store.create(job_id, self.owner, dish['id'], plate_diameter_cm=plate_diameter_cm)
        return job_id, dish['id'], folder

    def provider(self, timeout=10):
        return TripoSRProvider(Path(sys.executable), self.runtime, self.assets, timeout)

    def test_subprocess_promotes_artifacts_and_preserves_provenance(self):
        job_id, dish_id, folder = self.queue('success')
        job = process_one(self.store, self.provider())
        self.assertEqual((job['id'], job['status'], job['provider']), (job_id, 'succeeded', 'triposr'))
        self.assertEqual((folder / 'model.glb').read_bytes(), self.glb)
        self.assertEqual(json.loads((folder / 'result.json').read_text())['provider'], 'triposr')
        self.assertEqual(self.store.dish(dish_id, self.owner)['asset_status'], 'review')
        self.assertIsNone(self.store.public_dish(dish_id))

    def test_failures_leave_no_artifacts_and_never_fall_back_to_mock(self):
        for mode in ('timeout', 'exit', 'invalid_glb', 'wrong_provider'):
            with self.subTest(mode=mode):
                job_id, dish_id, folder = self.queue(mode)
                with self.assertLogs(level='ERROR'):
                    job = process_one(self.store, self.provider(timeout=1 if mode == 'timeout' else 10))
                self.assertEqual((job['status'], job['provider'], job['error']),
                                 ('failed', 'triposr', 'generation_failed'))
                self.assertEqual([path.name for path in folder.iterdir()], ['input.png'])
                self.assertEqual(self.store.dish(dish_id, self.owner)['asset_status'], 'failed')
                self.assertTrue(self.store.retry(job_id))
                (self.weights / 'mode').write_text('success', encoding='utf-8')
                self.assertEqual(process_one(self.store, self.provider())['status'], 'succeeded')

    def test_quick_look_records_package_digest_without_replacing_the_glb(self):
        _, _, folder = self.queue('success', plate_diameter_cm=27.5)
        package = b'fixture package'

        def exporter(command, *, check, timeout, stdout):
            self.assertEqual(Path(command[2]).read_bytes(), self.glb)
            self.assertEqual(command[-1], sha256(self.glb).hexdigest())
            self.assertEqual(command[4:6], ['--width-cm', '27.5'])
            self.assertTrue(check)
            self.assertEqual(timeout, 45)
            Path(command[3]).write_bytes(package)

        with patch('backend.app.worker.subprocess.run', side_effect=exporter):
            finished = process_one(self.store, MockProvider(), quick_look_python=Path(sys.executable))
        self.assertEqual(finished['status'], 'succeeded')
        self.assertEqual((folder / 'model.glb').read_bytes(), self.glb)
        self.assertEqual((folder / 'model.usdz').read_bytes(), package)
        result = json.loads((folder / 'result.json').read_text())
        self.assertEqual(result['quick_look'], {
            'status': 'succeeded', 'model_path': 'model.usdz', 'sha256': sha256(package).hexdigest(),
            'plate_diameter_cm': 27.5,
        })

    def test_quick_look_failure_preserves_glb_and_clears_stale_package(self):
        _, _, folder = self.queue('success')
        package = folder / 'model.usdz'
        package.write_bytes(b'old attempt')
        with self.assertLogs(level='WARNING'):
            finished = process_one(self.store, self.provider(), quick_look_python=folder / 'missing-python')
        self.assertEqual(finished['status'], 'succeeded')
        self.assertEqual((folder / 'model.glb').read_bytes(), self.glb)
        self.assertFalse(package.exists())
        self.assertEqual(json.loads((folder / 'result.json').read_text())['quick_look'], {'status': 'failed'})

    def test_missing_assets_do_not_allow_triposr_startup(self):
        (self.weights / 'model.ckpt').unlink()
        with self.assertRaisesRegex(ValueError, 'model.ckpt'):
            self.provider()

    def test_glb_check_rejects_wrong_length_external_image_and_oversize(self):
        path = self.root / 'model.glb'
        path.write_bytes(self.glb)
        validate_glb(path)
        path.write_bytes(self.glb[:-4])
        with self.assertRaisesRegex(ValueError, 'header'):
            validate_glb(path)
        size, _ = struct.unpack_from('<I4s', self.glb, 12)
        document = json.loads(self.glb[20:20 + size])
        document['images'] = [{'uri': 'external.png'}]
        chunk = json.dumps(document).encode('utf-8')
        chunk += b' ' * (-len(chunk) % 4)
        remainder = self.glb[20 + size:]
        header = struct.pack('<4sIII4s', b'glTF', 2, 20 + len(chunk) + len(remainder), len(chunk), b'JSON')
        path.write_bytes(header + chunk + remainder)
        with self.assertRaisesRegex(ValueError, 'images must be embedded'):
            validate_glb(path)
        with path.open('r+b') as stream:
            stream.truncate(MAX_MODEL_BYTES + 1)
        with self.assertRaisesRegex(ValueError, 'size'):
            validate_glb(path)
