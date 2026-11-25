"""Compare a foreground mask against the existing preprocessing pipeline on one photo."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import math
import shutil
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw, ImageOps
from skimage import __version__ as skimage_version
from skimage.segmentation import random_walker


U2NETP_SHA256 = '309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8'


def include_plate(mask, outline):
    """Include a reviewed plate polygon in normalized, oriented photo coordinates."""
    if not isinstance(outline, list) or len(outline) < 3:
        raise ValueError('The plate outline needs at least three points')
    points = []
    for x, y in outline:
        if not all(math.isfinite(v) and 0 <= v <= 1 for v in (x, y)):
            raise ValueError('Plate outline coordinates must be in [0, 1]')
        points.append((round(x * (mask.width - 1)), round(y * (mask.height - 1))))
    if abs(sum(x * points[i-1][1] - y * points[i-1][0] for i, (x,y) in enumerate(points))) < 1:
        raise ValueError('Plate outline has zero area')
    combined = mask.copy()
    ImageDraw.Draw(combined).polygon(points, fill=255)
    return combined


def prepare_upload(source, destination, weights, runtime):
    """Prepare a new Level 3 upload with the same normalizer as Level 2."""
    sys.path.insert(0, str(runtime))
    from ai.data_prepare import normalize_image

    with Image.open(source) as image:
        mask = pretrained_mask(ImageOps.exif_transpose(image).convert('RGB'), weights)
    mask_path = destination.with_name('mask.png')
    mask.save(mask_path)
    normalize_image(source, destination, 512, mask_path=mask_path)


def pretrained_mask(photo, weights):
    """Apply rembg's U2-Net small checkpoint with CPU ONNX Runtime."""
    import onnxruntime as ort

    if sha256(weights.read_bytes()).hexdigest() != U2NETP_SHA256:
        raise ValueError('Unexpected U2-Net checkpoint')
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    session = ort.InferenceSession(str(weights), options, providers=['CPUExecutionProvider'])
    resized = photo.convert('RGB').resize((320, 320), Image.Resampling.LANCZOS)
    rgb = np.asarray(resized, dtype=np.float32)
    rgb /= max(rgb.max(), 1)
    tensor = ((rgb - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]).astype(np.float32)
    feed = {session.get_inputs()[0].name: tensor.transpose(2, 0, 1)[None]}
    scores = session.run([session.get_outputs()[0].name], feed)[0][0, 0]
    if not np.isfinite(scores).all() or np.ptp(scores) < 1e-6:
        raise ValueError('No usable foreground response')
    alpha = Image.fromarray(np.uint8((scores - scores.min()) / np.ptp(scores) * 255))
    return alpha.resize(photo.size, Image.Resampling.LANCZOS).point(lambda v: 255 if v >= 128 else 0)


def foreground_mask(photo):
    """Estimate the foreground of a centered dish with visible background at the frame."""
    sample = photo.copy()
    sample.thumbnail((256, 256), Image.Resampling.LANCZOS)
    width, height = sample.size
    if min(width, height) < 16:
        raise ValueError('The shortest side must be at least 16 pixels.')
    y, x = np.ogrid[:height, :width]
    radius = ((x + 0.5 - width / 2) / width) ** 2 + ((y + 0.5 - height / 2) / height) ** 2
    seeds = np.zeros((height, width), dtype=np.uint8)
    seeds[radius < 0.12 ** 2] = 2
    seeds[[0, -1], :] = 1
    seeds[:, [0, -1]] = 1
    labels = random_walker(np.asarray(sample), seeds, beta=130, mode='cg_j', channel_axis=-1)
    return Image.fromarray(np.uint8(labels == 2) * 255).resize(photo.size, Image.Resampling.NEAREST)


def attach_evidence(run, job):
    """Install a completed comparison into its source upload's private history."""
    from tools.project_control.showcase.export_quicklook import export_quicklook

    report = json.loads((run / 'comparison.json').read_text())
    sources = [job / name for name in ('original.jpg', 'original.png', 'input.png')]
    source = next((p for p in sources if p.is_file() and
                   sha256(p.read_bytes()).hexdigest() == report['source_sha256']), None)
    if source is None:
        raise ValueError('This job does not contain the photo used for the pilot.')
    folders = {'random_walker': 'segmentation-pilot', 'u2netp': 'segmentation-u2netp',
               'u2netp_with_plate': 'segmentation-reviewed-plate'}
    destination = job / folders[report['segmentation']]
    if destination.exists():
        raise FileExistsError(destination)
    with TemporaryDirectory(dir=job) as temp:
        stage = Path(temp) / 'evidence'
        stage.mkdir()
        shutil.copyfile(run / 'mask.png', stage / 'mask.png')
        with Image.open(source) as im, Image.open(stage / 'mask.png') as mask:
            rgb = ImageOps.exif_transpose(im).convert('RGB')
            cutout = Image.composite(rgb, Image.new('RGB', rgb.size, '#b5d4cf'), mask)
            sheet = Image.new('RGB', (900, 260), 'white')
            draw = ImageDraw.Draw(sheet)
            for idx, (label, tile) in enumerate([('Saved input', rgb), ('Mask', mask), ('Retained', cutout)]):
                tile.thumbnail((292, 225))
                sheet.paste(tile, (idx * 300 + (300 - tile.width) // 2, 4))
                draw.text((idx * 300 + 8, 235), label, fill='black')
            sheet.save(stage / 'mask-review.jpg')
        for level in ('level-2', 'level-3'):
            model = stage / (level + '.glb')
            shutil.copyfile(run / level / 'model.glb', model)
            export_quicklook(model, stage / (level + '.usdz'), report['levels'][level]['mesh_sha256'])
        report['usdz_display_width_cm'] = 24
        (stage / 'comparison.json').write_text(json.dumps(report, indent=2) + '\n')
        stage.rename(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('photo', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--runtime', type=Path, required=True)
    parser.add_argument('--assets', type=Path, required=True)
    parser.add_argument('--u2netp-weights', type=Path, help='Use the pinned pretrained segmentation model')
    parser.add_argument('--plate-outline', type=Path, help='JSON polygon for assisted plate inclusion')
    parser.add_argument('--attach-job', type=Path, help='Private job folder containing the source photo')
    args = parser.parse_args()
    if args.plate_outline and not args.u2netp_weights:
        parser.error('--plate-outline requires --u2netp-weights')
    # Reuse the pinned Level 2 normalizer and the worker's checked CPU provider.
    sys.path.insert(0, str(args.runtime.resolve()))
    from ai.data_prepare import normalize_image
    from backend.app.triposr_provider import TripoSRProvider

    provider = TripoSRProvider(Path(sys.executable), args.runtime, args.assets)
    args.output.mkdir(parents=True, exist_ok=False)
    source = args.output / ('source' + args.photo.suffix.lower())
    shutil.copyfile(args.photo, source)
    with Image.open(source) as image:
        rgb = ImageOps.exif_transpose(image).convert('RGB')
    mask = args.output / 'mask.png'
    estimated = pretrained_mask(rgb, args.u2netp_weights) if args.u2netp_weights else foreground_mask(rgb)
    if args.plate_outline:
        outline = json.loads(args.plate_outline.read_text())
        estimated = include_plate(estimated, outline)
    estimated.save(mask)
    report = {'source_sha256': sha256(source.read_bytes()).hexdigest(),
              'segmentation': 'random_walker', 'skimage': skimage_version,
              'foreground_fraction': float(np.asarray(estimated).mean() / 255),
              'physical_ar': 'pending', 'levels': {}}
    if args.u2netp_weights:
        import onnxruntime as ort
        report.update(segmentation='u2netp', segmentation_weights_sha256=U2NETP_SHA256,
                      onnxruntime=ort.__version__, mask_threshold=128)
        if args.plate_outline:
            report.update(segmentation='u2netp_with_plate', reviewed_plate_outline=outline)
    for name, mask_path in [('level-2', None), ('level-3', mask)]:
        folder = args.output / name
        folder.mkdir()
        image = folder / 'input.png'
        normalize_image(source, image, 512, mask_path=mask_path)
        result = provider.generate(image, folder)
        report['levels'][name] = result
        (args.output / 'comparison.json').write_text(json.dumps(report, indent=2) + '\n')
    if args.attach_job:
        attach_evidence(args.output, args.attach_job)


if __name__ == '__main__':
    main()
