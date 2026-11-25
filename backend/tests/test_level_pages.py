"""Regression coverage for the level catalog, historical results and verified Latest."""

from hashlib import sha256
from html import escape
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from ai.level_registry import LEVEL_BY_KEY, segmentation_configured
from backend.app.main import create_app
from tools.project_control.showcase.showcase_layout import navigation, write_entry_pages


class LevelPagesTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.gallery = self.root / 'gallery'
        self.gallery.mkdir()

        def document(output, filename, title, body, **options):
            (output / filename).write_text(f'<title>{title}</title><nav>{navigation(filename)}</nav>{body}', encoding='utf-8')

        def link(path, label, css=''):
            return f'<a href="{path}">{escape(label)}</a>'

        write_entry_pages(self.gallery, [], [], True, 'original.png', document, lambda path, label: path,
                          link, has_upload=True, segmentation_enabled=True)
        self.app = create_app(self.root / 'data', showcase_dir=self.gallery, local_preview=True)
        self.store = self.app.state.store
        self.client = TestClient(self.app, base_url='http://127.0.0.1:8010', client=('127.0.0.1', 50001))
        self.addCleanup(self.client.close)

    def test_catalog_and_legacy_routes(self):
        self.assertEqual(len(LEVEL_BY_KEY), 13)
        self.assertEqual(LEVEL_BY_KEY['meta-learning'][0], 12)
        self.assertEqual(LEVEL_BY_KEY['photorealistic'][0], 13)
        self.assertEqual(navigation('ai-levels.html').count('<li>'), 3)
        self.assertNotIn('my-generations.html', navigation('ai-levels.html'))
        for key, (number, name) in LEVEL_BY_KEY.items():
            page = self.client.get(f'/level-{key}.html')
            self.assertEqual(page.status_code, 200)
            self.assertIn(f'Level {number} — {name}', page.text)
            self.assertIn(f'assets/level-{key}-qr.png', page.text)
            self.assertEqual(f'href="/ai/{key}"' in page.text, number <= 3)
        self.assertEqual(self.client.get('/level-unknown.html').status_code, 404)
        self.assertEqual(self.client.get('/my-generations.html').status_code, 200)
        self.assertIn('data-generation-level="triposr"', self.client.get('/ai/triposr').text)
        self.assertIn('data-generation-level="preprocessing"', self.client.get('/ai/preprocessing').text)

    def test_history_and_result_qr_are_owner_scoped(self):
        self.assertEqual(self.client.get('/jobs?level=triposr').status_code, 401)
        self.client.get('/level-triposr.html')
        owner = self.client.get('/auth/me').json()
        other = self.store.create_owner('Other')
        ids = [str(uuid4()) for _ in range(3)]
        for job_id, key, owner_id in zip(ids, ('triposr', 'preprocessing', 'triposr'), (owner['id'], owner['id'], other['id'])):
            self.store.create(job_id, owner_id, generation_level=key)
        for key, expected in (('triposr', [ids[0]]), ('preprocessing', [ids[1]]), ('segmentation', [])):
            self.assertEqual([job['id'] for job in self.client.get('/jobs?level=' + key).json()], expected)
        self.assertIsNone(self.client.get('/jobs?level=triposr').json()[0]['published_qr'])
        self.assertEqual(self.client.get('/jobs/' + ids[0] + '/qr.png').headers['content-type'], 'image/png')
        for suffix in ('qr.png', 'measurements', 'model-input', 'mask'):
            self.assertEqual(self.client.get(f'/jobs/{ids[2]}/{suffix}').status_code, 404)

    def test_untrusted_checkpoint_and_result_provenance(self):
        checkpoint = self.root / 'wrong.onnx'
        checkpoint.write_bytes(b'wrong weights')
        with patch.dict('os.environ', MENUAR_U2NETP_WEIGHTS=str(checkpoint)):
            self.assertFalse(segmentation_configured())
            self.assertEqual(self.client.get('/ai/segmentation').status_code, 503)
        with patch('backend.app.main.segmentation_configured', return_value=True):
            self.assertIn('data-generation-level="preprocessing"', self.client.get('/ai/latest').text)
            owner = self.client.get('/auth/me').json()
            job_id = str(uuid4())
            self.store.create(job_id, owner['id'], generation_level='segmentation')
            self.store.claim()
            self.store.finish(job_id, 'succeeded', provider='triposr')
            folder = self.store.root / job_id
            folder.mkdir()
            record = dict(generation_level='segmentation', provider='triposr', status='succeeded', segmentation='u2netp')
            for filename, field in [('mask.png', 'mask_sha256'), ('preprocessed.png', 'input_sha256'), ('model.glb', 'mesh_sha256')]:
                (folder / filename).write_bytes(filename.encode())
                record[field] = sha256(filename.encode()).hexdigest()
            (folder / 'result.json').write_text(json.dumps(record))
            self.assertEqual(self.client.get('/ai/latest/status').json()['number'], 3)
            (folder / 'model.glb').write_bytes(b'changed')
            self.assertEqual(self.client.get('/ai/latest/status').json()['number'], 2)
