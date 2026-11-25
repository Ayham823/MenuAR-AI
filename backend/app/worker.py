"""Run the provider in a separate process from HTTP requests."""
import argparse
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time

from backend.app.mock_provider import MockProvider, Provider
from backend.app.dish_store import DishStore as Store
from backend.app.glb import validate_glb
from backend.app.triposr_provider import TripoSRProvider


QUICK_LOOK_EXPORTER = (Path(__file__).resolve().parents[2]
                       / 'tools/project_control/showcase/export_quicklook.py')


def export_job_quick_look(python: Path, model: Path, folder: Path, plate_diameter_cm: float | None):
    package = model.with_name('model.usdz')
    command = [str(python.absolute()), str(QUICK_LOOK_EXPORTER), str(model.resolve()), str(package.resolve())]
    if plate_diameter_cm is not None:
        command.extend(('--width-cm', str(plate_diameter_cm)))
    try:
        command.extend(('--source-sha256', sha256(model.read_bytes()).hexdigest()))
        subprocess.run(command, check=True, timeout=45, stdout=subprocess.DEVNULL)
        if not 0 < package.stat().st_size <= 64 * 1024 * 1024:
            raise ValueError('Quick Look package size is outside supported limits')
        package_digest = sha256(package.read_bytes()).hexdigest()
        package.replace(folder / package.name)
    except (OSError, ValueError, subprocess.SubprocessError):
        logging.warning('Quick Look export failed for job %s; preserving the GLB', folder.name,
                        exc_info=True)
        return {'status': 'failed'}
    package_metadata = {'status': 'succeeded', 'model_path': package.name, 'sha256': package_digest}
    if plate_diameter_cm is not None:
        package_metadata['plate_diameter_cm'] = plate_diameter_cm
    return package_metadata


def process_one(store: Store, provider: Provider | None = None, *, quick_look_python: Path | None = None):
    job_id = store.claim()
    if job_id is None:
        return None
    folder = store.root / job_id
    active_provider = provider if provider is not None else MockProvider()
    try:
        (folder / 'model.usdz').unlink(missing_ok=True)
        with TemporaryDirectory(prefix='.generation-', dir=folder) as temp:
            staging = Path(temp)
            row = store.get(job_id)
            image = folder / 'input.png'
            if row['generation_level'] in ('preprocessing', 'segmentation'):
                source = next((folder / name for name in ('original.png', 'original.jpg')
                               if (folder / name).is_file()), image)
                image = staging / 'preprocessed.png'
                if row['generation_level'] == 'segmentation':
                    active_provider.prepare_segmented_input(source, image)
                else:
                    active_provider.prepare_preprocessed_input(source, image)
            result = active_provider.generate(image, staging)
            if result.get('status') != 'succeeded' or result.get('model_path') != 'model.glb':
                raise ValueError('provider violated output contract')
            model = staging / 'model.glb'
            validate_glb(model)
            metadata_file = staging / 'result.json'
            metadata = json.loads(metadata_file.read_text(encoding='utf-8'))
            metadata['generation_level'] = row['generation_level']
            if row['generation_level'] == 'segmentation':
                metadata['segmentation'] = 'u2netp'
                metadata['segmentation_target'] = 'auto'
                outline = folder / 'plate-outline.json'
                if outline.is_file():
                    metadata.update(segmentation='u2netp_with_plate',
                                    reviewed_plate_outline=json.loads(outline.read_text()))
                target_path = folder / 'segmentation-target.json'
                if target_path.is_file():
                    target = json.loads(target_path.read_text())
                    metadata.update(segmentation='reviewed_polygon', segmentation_target=target['target'],
                                    reviewed_outline=target['outline'])
                automatic = staging / 'automatic-mask.png'
                if automatic.is_file():
                    metadata['automatic_mask_sha256'] = sha256(automatic.read_bytes()).hexdigest()
                    automatic.replace(folder / automatic.name)
                metadata['mask_sha256'] = sha256((staging / 'mask.png').read_bytes()).hexdigest()
                (staging / 'mask.png').replace(folder / 'mask.png')
            if quick_look_python is not None:
                plate_diameter_cm = row['plate_diameter_cm']
                metadata['quick_look'] = export_job_quick_look(quick_look_python, model, folder, plate_diameter_cm)
            metadata_file.write_text(json.dumps(metadata, indent=2) + '\n', encoding='utf-8')
            if image.parent == staging:
                image.replace(folder / 'preprocessed.png')
            metadata_file.replace(folder / 'result.json')
            model.replace(folder / 'model.glb')
    except Exception:
        logging.exception('Generation failed for job %s', job_id)
        store.finish(job_id, 'failed', 'generation_failed',
                     provider=getattr(active_provider, 'name', 'unknown'))
    else:
        store.finish(job_id, 'succeeded', provider=result.get('provider', 'unknown'))
    return store.get(job_id)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=Path(os.environ.get('MENUAR_DEMO_DIR', '.local/menuar-demo')))
    parser.add_argument('--once', action='store_true')
    parser.add_argument('--provider', choices=('mock', 'triposr'), default='mock')
    parser.add_argument('--triposr-python', type=Path)
    parser.add_argument('--triposr-runtime', type=Path)
    parser.add_argument('--triposr-assets', type=Path)
    parser.add_argument('--triposr-timeout', type=int, default=300, metavar='SECONDS')
    parser.add_argument('--quick-look-python', type=Path,
                        help='Opt in to USDZ export with a Python environment containing usd-core and trimesh')
    args = parser.parse_args()
    if args.quick_look_python is not None and (
            not args.quick_look_python.is_file() or not os.access(args.quick_look_python, os.X_OK)):
        parser.error('--quick-look-python requires an executable Python')
    provider = MockProvider()
    if args.provider == 'triposr':
        if not all((args.triposr_python, args.triposr_runtime, args.triposr_assets)):
            parser.error('triposr requires --triposr-python, --triposr-runtime and --triposr-assets')
        try:
            provider = TripoSRProvider(args.triposr_python, args.triposr_runtime,
                                       args.triposr_assets, args.triposr_timeout)
        except ValueError as exc:
            parser.error(str(exc))
    store = Store(args.data_dir)
    while True:
        result = process_one(store, provider, quick_look_python=args.quick_look_python)
        if args.once:
            print(json.dumps(result))
            return
        if result is None:
            time.sleep(0.5)


if __name__ == '__main__':
    main()
