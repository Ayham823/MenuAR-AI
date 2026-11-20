"""Run the provider in a separate process from HTTP requests."""
import argparse
import json
import logging
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time

from backend.app.mock_provider import MockProvider, Provider
from backend.app.dish_store import DishStore as Store
from backend.app.glb import validate_glb
from backend.app.triposr_provider import TripoSRProvider


def process_one(store: Store, provider: Provider | None = None):
    job_id = store.claim()
    if job_id is None:
        return None
    folder = store.root / job_id
    active_provider = provider if provider is not None else MockProvider()
    try:
        with TemporaryDirectory(prefix='.generation-', dir=folder) as temp:
            staging = Path(temp)
            result = active_provider.generate(folder / 'input.png', staging)
            if result.get('status') != 'succeeded' or result.get('model_path') != 'model.glb':
                raise ValueError('provider violated output contract')
            model = staging / 'model.glb'
            validate_glb(model)
            (staging / 'result.json').replace(folder / 'result.json')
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
    args = parser.parse_args()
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
        result = process_one(store, provider)
        if args.once:
            print(json.dumps(result))
            return
        if result is None:
            time.sleep(0.5)


if __name__ == '__main__':
    main()
