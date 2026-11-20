"""Run the provider in a separate process from HTTP requests."""
import argparse
import json
import logging
import os
from pathlib import Path
import time

from backend.app.mock_provider import MockProvider, Provider
from backend.app.dish_store import DishStore as Store


def process_one(store: Store, provider: Provider | None = None):
    job_id = store.claim()
    if job_id is None:
        return None
    folder = store.root / job_id
    try:
        result = (provider or MockProvider()).generate(folder/'input.png', folder)
        if (result.get('status') != 'succeeded' or result.get('model_path') != 'model.glb'
                or not (folder/'model.glb').is_file()):
            raise ValueError('provider violated output contract')
        store.finish(job_id, 'succeeded', provider=result.get('provider', 'unknown'))
    except Exception:
        logging.exception('Generation failed for job %s', job_id)
        store.finish(job_id, 'failed', 'generation_failed')
    return store.get(job_id)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=Path(os.environ.get('MENUAR_DEMO_DIR', '.local/menuar-demo')))
    parser.add_argument('--once', action='store_true')
    args = parser.parse_args()
    store = Store(args.data_dir)
    while True:
        result = process_one(store)
        if args.once:
            print(json.dumps(result))
            return
        if result is None:
            time.sleep(0.5)


if __name__ == '__main__':
    main()
