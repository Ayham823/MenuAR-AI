"""Evaluate paired views with explicit camera metadata or rasterize aligned GLB masks."""
import argparse
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw
from skimage.metrics import structural_similarity

from ai.data_prepare import read_json
from scripts.check_manifest import asset_path, sha256


def camera_spec(camera):
    if not isinstance(camera, dict) or camera.get('projection') != 'orthographic':
        raise ValueError('expected an orthographic camera')
    width, height = camera['width'], camera['height']
    if any(type(v) is not int or not 7 <= v <= 2048 for v in (width, height)):
        raise ValueError('camera dimensions must be integers in [7, 2048]')
    matrix = np.asarray(camera['world_to_camera'], dtype=float)
    bounds = np.asarray(camera['bounds'], dtype=float)
    if (matrix.shape != (4, 4) or not np.isfinite(matrix).all()
            or not np.allclose(matrix[3], [0, 0, 0, 1])
            or not np.allclose(matrix[:3, :3] @ matrix[:3, :3].T, np.eye(3), atol=1e-6)
            or not np.isclose(np.linalg.det(matrix[:3, :3]), 1)):
        raise ValueError('world_to_camera must be a finite rigid 4x4 matrix')
    if bounds.shape != (4,) or not np.isfinite(bounds).all() or not (bounds[0] < bounds[1] and bounds[2] < bounds[3]):
        raise ValueError('bounds must be [left,right,bottom,top] with increasing edges')
    if not isinstance(camera.get('units'), str) or not camera['units'].strip():
        raise ValueError('camera units must be explicit')
    return width, height, matrix, bounds


def silhouette(mesh, camera):
    width, height, matrix, (left, right, bottom, top) = camera_spec(camera)
    vertices = np.asarray(mesh.vertices, dtype=float)
    if not np.isfinite(vertices).all() or not len(mesh.faces):
        raise ValueError('mesh must have finite vertices and triangles')
    local = vertices @ matrix[:3, :3].T + matrix[:3, 3]
    # Orthographic masks use a shared XY plane. The caller controls scale and alignment.
    pixels = np.column_stack(((local[:, 0]-left)/(right-left)*width,
                              (top-local[:, 1])/(top-bottom)*height))
    mask = Image.new('L', (width, height))
    draw = ImageDraw.Draw(mask)
    for a, b, c in pixels[mesh.faces]:
        first, second = b-a, c-a
        if abs(first[0]*second[1]-first[1]*second[0]) > 1e-12:
            draw.polygon([tuple(a), tuple(b), tuple(c)], fill=255)
    return mask


def read_image(path, mode, size):
    with Image.open(path) as image:
        if image.size != size:
            raise ValueError('image dimensions do not match declared camera')
        return np.asarray(image.convert(mode))


def pair_scores(row, root, perceptual=None):
    width, height, *_ = camera_spec(row['camera'])
    size = width, height
    reference = read_image(asset_path(root, row['reference_mask']), 'L', size) >= 128
    if not reference.any():
        raise ValueError('reference mask has no foreground')
    prediction = read_image(asset_path(root, row['prediction_mask']), 'L', size) >= 128
    result = {'silhouette_iou': float((prediction & reference).sum()/(prediction | reference).sum())}
    rgb_keys = {'prediction_rgb', 'reference_rgb'} & row.keys()
    if perceptual and len(rgb_keys) != 2:
        raise ValueError('LPIPS requires RGB images for every view')
    if rgb_keys:
        if len(rgb_keys) != 2:
            raise ValueError('paired RGB paths must be supplied together')
        predicted_rgb = read_image(asset_path(root, row['prediction_rgb']), 'RGB', size)
        reference_rgb = read_image(asset_path(root, row['reference_rgb']), 'RGB', size)
        result['ssim'] = float(structural_similarity(reference_rgb, predicted_rgb, channel_axis=-1, data_range=255))
        if perceptual:
            result['lpips_squeeze'] = perceptual(predicted_rgb, reference_rgb)
    return result


def make_lpips():
    import lpips
    import torch

    torch.set_num_threads(4)
    # The underlying weight download may print to stdout on the first run.
    with redirect_stdout(sys.stderr):
        model = lpips.LPIPS(net='squeeze', version='0.1', verbose=False).eval()
    trunk = Path(torch.hub.get_dir())/'checkpoints/squeezenet1_1-b8a52dc0.pth'
    linear = Path(lpips.__file__).parent/'weights/v0.1/squeeze.pth'
    provenance = {'model': 'LPIPS v0.1 SqueezeNet', 'trunk_sha256': sha256(trunk),
                  'linear_sha256': sha256(linear), 'torch': torch.__version__}

    def distance(prediction, reference):
        if min(prediction.shape[:2]) < 64:
            raise ValueError('LPIPS requires width and height of at least 64, without implicit resizing')
        def tensor(image):
            return torch.tensor(image, dtype=torch.float32).permute(2, 0, 1).unsqueeze(0)/127.5-1
        with torch.inference_mode():
            return model(tensor(prediction), tensor(reference)).item()

    return distance, provenance


def evaluate(payload, root, perceptual=None):
    if payload.get('purpose') != 'development' or not isinstance(payload.get('views'), list) or not payload['views']:
        raise ValueError('expected a nonempty development-only view manifest')
    seen, views, objects = set(), [], {}
    for row in payload['views']:
        ident = row['object_id'], row['view_id']
        if any(not isinstance(value, str) or not value.strip() for value in ident) or ident in seen:
            raise ValueError('duplicate or invalid object/view ID')
        seen.add(ident)
        if row.get('split') != 'development':
            raise ValueError('only development views are accepted')
        scores = pair_scores(row, root, perceptual)
        views.append({'object_id': ident[0], 'view_id': ident[1]} | scores)
        objects.setdefault(ident[0], []).append(scores)

    def average(rows):
        return {metric: sum(row[metric] for row in rows)/len(rows)
                for metric in ('silhouette_iou', 'ssim', 'lpips_squeeze') if all(metric in row for row in rows)}

    per_object = [{'object_id': ident, 'views': len(rows)} | average(rows) for ident, rows in objects.items()]
    return {'purpose': 'development', 'per_view': views, 'per_object': per_object,
            'macro_average': average(per_object)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    render = commands.add_parser('mask')
    render.add_argument('mesh', type=Path)
    render.add_argument('camera', type=Path)
    render.add_argument('output', type=Path)
    metrics = commands.add_parser('score')
    metrics.add_argument('manifest', type=Path)
    metrics.add_argument('--lpips', action='store_true', help='Use official LPIPS v0.1 SqueezeNet on CPU')
    args = parser.parse_args()
    try:
        if args.command == 'mask':
            import trimesh
            if args.mesh.suffix.lower() != '.glb':
                raise ValueError('mask rendering requires a self-contained GLB')
            mesh = trimesh.load(args.mesh, force='mesh', allow_remote=False)
            with args.output.open('xb') as output:
                silhouette(mesh, read_json(args.camera)).save(output, 'PNG')
        else:
            distance, metric_details = make_lpips() if args.lpips else (None, None)
            result = evaluate(read_json(args.manifest), args.manifest.parent, distance)
            if metric_details:
                result['lpips_provenance'] = metric_details
            print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, ImportError, RuntimeError) as exc:
        parser.exit(1, f'Evaluation failed: {exc}\n')


if __name__ == '__main__':
    main()
