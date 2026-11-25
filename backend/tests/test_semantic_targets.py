"""Verify reviewed segmentation semantics and upload validation through the dish API."""
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from ai.plate_outline import reviewed_mask
from backend.app.main import create_app


class SegmentationTargetTests(unittest.TestCase):
    def test_disconnected_food_regions_exclude_the_background(self):
        regions = [[[0, 0], [.2, 0], [.2, .2], [0, .2]],
                   [[.8, .8], [1, .8], [1, 1], [.8, 1]]]
        mask = reviewed_mask((101, 101), regions)
        self.assertEqual([mask.getpixel(p) for p in [(5, 5), (50, 50), (95, 95)]], [255, 0, 255])
        with self.assertRaises(ValueError):
            reviewed_mask((101, 101), regions * 9)

    @patch('backend.app.main.segmentation_configured', return_value=True)
    def test_reviewed_targets_are_bound_to_jobs_and_require_valid_regions(self, _):
        with TemporaryDirectory() as temp:
            app = create_app(Path(temp))
            owner = app.state.store.create_owner('Reviewer')
            photo = io.BytesIO()
            Image.new('RGB', (80, 80), 'white').save(photo, 'PNG')
            files = {'file': ('original.png', photo.getvalue(), 'image/png')}
            outline = [[0, 0], [.5, 1], [1, 0]]
            with TestClient(app, headers={'Authorization': 'Bearer ' + owner['token']}) as client:
                for target in ('food_only', 'food_and_plate', 'complete_meal'):
                    dish_id = client.post('/dishes', json={'name': target}).json()['id']
                    route = f'/dishes/{dish_id}/image'
                    form = {'segmentation_target': target, 'generation_level': 'segmentation'}
                    self.assertEqual(client.post(route, data=form, files=files).status_code, 422)
                    form['plate_outline'] = json.dumps(outline)
                    bad = client.post(route, data=dict(form, generation_level='triposr'), files=files)
                    self.assertEqual(bad.status_code, 422)
                    response = client.post(route, data=form, files=files)
                    self.assertEqual(response.status_code, 202)
                    directory = Path(temp) / response.json()['id']
                    record = json.loads((directory/'segmentation-target.json').read_text())
                    self.assertEqual(record, {'target': target, 'method': 'reviewed_polygon', 'outline': outline})
                    self.assertFalse((directory/'plate-outline.json').exists())
                    self.assertEqual(client.get('/jobs').json()[0]['segmentation_target'], target)
