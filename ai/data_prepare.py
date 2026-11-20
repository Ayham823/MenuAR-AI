"""Prepare a verified manifest and assign deterministic object-level splits."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageOps

from scripts.check_manifest import asset_path, sha256, unique_keys, validate_manifest


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique_keys)


def write_json(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')


def assign_splits(records, seed):
    """Assign only an entirely unassigned research pool. Keep explicit holdouts fixed."""
    groups = defaultdict(set)
    identities = {}
    for record in records:
        ident = record['object_id']
        pair = (record['category'], record.get('split'))
        if not isinstance(ident, str) or not ident.strip() or not isinstance(pair[0], str) or not pair[0].strip():
            raise ValueError('object_id and category must be nonempty strings')
        if ident in identities and identities[ident] != pair:
            raise ValueError(f'inconsistent category or split for {ident}')
        identities[ident] = pair
        if pair[1] is None:
            if record.get('is_synthetic') is not False:
                raise ValueError('only explicit non-fixture records may enter the research pool')
            groups[pair[0]].add(ident)
    if not groups:
        return records
    if any(split in ('train', 'validation', 'locked_test') for _, split in identities.values()):
        raise ValueError('cannot repartition a pool containing assigned research splits')
    allocation = {}
    for category, ids in groups.items():
        if len(ids) < 3:
            raise ValueError(f'category {category!r} needs 3 objects for train/validation/locked_test')
        ranked = sorted(ids, key=lambda ident: (hashlib.sha256(f'{seed}\0{category}\0{ident}'.encode()).digest(), ident))
        holdout_count = max(1, len(ranked)//10)
        for index, ident in enumerate(ranked):
            allocation[ident] = ('locked_test' if index < holdout_count else
                                 'validation' if index < 2*holdout_count else 'train')
    return [record | {'split': allocation.get(record['object_id'], record.get('split'))} for record in records]


def normalize_image(path, destination, size, mask_path=None):
    with Image.open(path) as original:
        picture = ImageOps.exif_transpose(original).convert('RGBA')
    if mask_path:
        with Image.open(mask_path) as original_mask:
            mask = ImageOps.exif_transpose(original_mask).convert('L')
        if mask.size != picture.size:
            raise ValueError('mask and oriented image dimensions differ')
        picture.putalpha(mask.point(lambda value: 255 if value >= 128 else 0))
    bounds = picture.getchannel('A').getbbox()
    if not bounds:
        raise ValueError('empty foreground')
    picture = picture.crop(bounds)
    picture.thumbnail((size, size), Image.Resampling.LANCZOS)
    canvas = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    canvas.paste(picture, ((size-picture.width)//2, (size-picture.height)//2))
    canvas.save(destination, 'PNG')


def prepare(catalog, source_root, destination, size, seed=None):
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError(f'output already exists: {destination}')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='.data-prepare-', dir=destination.parent) as temp:
        staging = Path(temp)/'complete'
        result = prepare_into(catalog, source_root, staging, size, seed)
        staging.rename(destination)
    return result


def prepare_into(catalog, source_root, destination, size, seed):
    if not isinstance(catalog, dict) or not isinstance(catalog.get('records'), list):
        raise ValueError('catalog must be a manifest object with records')
    if not all(isinstance(record, dict) for record in catalog['records']):
        raise ValueError('catalog records must be objects')
    records = catalog['records']
    if seed is not None:
        records = assign_splits(records, seed)
    verified = dict(catalog, records=records)
    report = validate_manifest(verified, source_root)
    if not report['valid']:
        raise ValueError(json.dumps(report, ensure_ascii=False))
    destination.mkdir(exist_ok=False)
    output = []
    for index, record in enumerate(records):
        # Classification/normalization experiments are intentionally separated from the locked set.
        if record['split'] == 'locked_test':
            continue
        source = asset_path(source_root, record['image_path'])
        mask = asset_path(source_root, record['mask_path']) if record.get('mask_path') else None
        name = f'image-{index:06}.png'
        normalize_image(source, destination/name, size, mask)
        derived = {k: v for k, v in record.items() if k not in {'mesh_path', 'mask_path', 'camera_metadata', 'camera_path'}}
        output.append(derived | {'image_path': name, 'image_sha256': sha256(destination/name),
                                 'source_image_sha256': record['image_sha256']})
    if not output:
        raise ValueError('no non-locked records to prepare')
    transformed = dict(verified, records=output)
    derived_report = validate_manifest(transformed, destination)
    if not derived_report['valid']:
        raise ValueError(json.dumps(derived_report, ensure_ascii=False))
    # Store the audited assignment alongside the input manifest, retaining its original paths.
    write_json(destination/'assigned.json', verified)
    write_json(destination/'manifest.json', transformed)
    return {'prepared': len(output), 'locked_skipped': len(records)-len(output),
            'seed': seed, 'size': size}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--data-root', type=Path)
    parser.add_argument('--size', type=int, default=256, choices=range(16, 1025), metavar='16..1024')
    parser.add_argument('--split-seed', type=int)
    args = parser.parse_args()
    try:
        result = prepare(read_json(args.manifest), args.data_root or args.manifest.parent,
                         args.output, args.size, args.split_seed)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f'Preparation failed: {exc}\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
