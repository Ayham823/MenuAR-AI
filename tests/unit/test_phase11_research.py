"""Development cases for object assignment, transforms, and paired evaluation."""
import tempfile
from pathlib import Path
import unittest

import numpy as np
from PIL import Image
import trimesh

from ai.data_prepare import assign_splits, prepare, read_json
from ai.evaluate_views import evaluate, silhouette


class ResearchToolsTests(unittest.TestCase):
    def test_split_stable_across_view_order_preserves_holdout_and_groups(self):
        records = [{'object_id': str(i), 'category': 'food', 'is_synthetic': False} for i in range(5)]
        records += [dict(records[0]), dict(records[1], object_id='external', split='real_world_holdout')]
        result = assign_splits(records, 21)
        reordered = assign_splits(list(reversed(records)), 21)
        self.assertEqual(result, list(reversed(reordered)))
        self.assertEqual(result[0]['split'], result[5]['split'])
        self.assertEqual(result[-1]['split'], 'real_world_holdout')
        self.assertEqual({r['split'] for r in result[:5]}, {'train', 'validation', 'locked_test'})
        with self.assertRaisesRegex(ValueError, 'repartition'):
            assign_splits([result[0], records[1]], 22)

    def test_fixture_preprocess_and_failed_write_are_safe(self):
        fixture = Path(__file__).resolve().parents[2]/'data/examples/manifest_v0_1'
        catalog = read_json(fixture/'manifest.json')
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)/'prepared'
            self.assertEqual(prepare(catalog, fixture, output, 16)['prepared'], 2)
            prepared = read_json(output/'manifest.json')
            self.assertEqual(prepared['records'][0]['source_image_sha256'], catalog['records'][0]['image_sha256'])
            with Image.open(output/prepared['records'][0]['image_path']) as derived:
                self.assertEqual((derived.mode, derived.size), ('RGBA', (16, 16)))
            catalog['records'][1]['mask_path'] = 'missing.png'
            failed = Path(folder)/'failed'
            with self.assertRaises(ValueError):
                prepare(catalog, fixture, failed, 16)
            self.assertFalse(failed.exists())

    def test_common_camera_scores_identical_and_shifted_geometry(self):
        mesh = trimesh.creation.box()
        camera = {'projection': 'orthographic', 'world_to_camera': np.eye(4).tolist(),
                  'bounds': [-2, 2, -2, 2], 'width': 32, 'height': 32, 'units': 'fixture_units'}
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            reference = silhouette(mesh, camera)
            reference.save(root/'ref.png')
            mesh.apply_translation([.5, 0, 0])
            silhouette(mesh, camera).save(root/'shift.png')
            view = {'object_id': 'fixture', 'view_id': 'front', 'split': 'development', 'camera': camera,
                    'reference_mask': 'ref.png', 'prediction_mask': 'ref.png',
                    'reference_rgb': 'ref.png', 'prediction_rgb': 'ref.png'}
            matched = evaluate({'purpose': 'development', 'views': [view]}, root)['macro_average']
            self.assertEqual(matched, {'silhouette_iou': 1.0, 'ssim': 1.0})
            shifted = evaluate({'purpose': 'development', 'views': [dict(view, prediction_mask='shift.png')]}, root)
            self.assertTrue(0 < shifted['macro_average']['silhouette_iou'] < 1)
            with self.assertRaisesRegex(ValueError, 'only development'):
                evaluate({'purpose': 'development', 'views': [dict(view, split='locked_test')]}, root)
