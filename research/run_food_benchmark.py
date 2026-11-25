"""Exercise the actual upload API and CPU worker in a fresh development-only store."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import subprocess
import time

from fastapi.testclient import TestClient

from backend.app.main import create_app
from backend.app.triposr_provider import TripoSRProvider
from backend.app.worker import process_one
from scripts.check_manifest import sha256 as hash_asset, validate_manifest


def git_revision(directory):
    return subprocess.check_output(
        ['git', '-C', str(directory), 'rev-parse', 'HEAD'], text=True
    ).strip()


def run(args):
    manifest_bytes = args.manifest.read_bytes()
    payload = json.loads(manifest_bytes)
    records = payload['records']
    validation = validate_manifest(payload, args.manifest.parent)
    if not validation['valid'] or payload['purpose'] != 'development' or any(
        r['split'] != 'development' or r['is_synthetic'] for r in records
    ):
        raise ValueError(f'Expected a verified real development cohort: {validation}')
    if args.object:
        selected = set(args.object)
        records = [r for r in records if r['object_id'] in selected]
        if {r['object_id'] for r in records} != selected:
            raise ValueError('Unknown object ID')
    review = json.loads(args.review.read_text()) if args.review else None
    if review and (len(records) != 1 or args.level != ['segmentation']
                   or records[0]['sample_id'] != review['sample_id']
                   or records[0]['image_sha256'] != review['source_sha256']):
        raise ValueError('A reviewed mask applies to its exact source photo and Level 3')
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output/'source-manifest.json').write_bytes(manifest_bytes)
    provider = TripoSRProvider(args.research_python, args.runtime, args.assets)
    app = create_app(args.output / 'store', local_preview=False)
    client = TestClient(app)
    store = app.state.store
    owner = store.create_owner('Licensed development cohort')
    client.headers['Authorization'] = 'Bearer ' + owner['token']
    info = {
        'dataset_version': payload['dataset_version'], 'levels': args.level,
        'source_commit': git_revision(Path(__file__).resolve().parents[1]),
        'runner_commit': git_revision(args.runtime), 'upstream_commit': git_revision(args.assets/'TripoSR'),
        'manifest_sha256': sha256(manifest_bytes).hexdigest(),
        'benchmark_script_sha256': hash_asset(Path(__file__)),
        'machine': platform.machine(), 'model_checkpoint_sha256': hash_asset(args.assets/'weights/model.ckpt'),
        'cpu_threads_requested': os.environ.get('OMP_NUM_THREADS'),
        'physical_ar': 'pending', 'sample_ids': [r['sample_id'] for r in records],
    }
    (args.output/'cohort.json').write_text(json.dumps(info, indent=2) + '\n')
    with client, (args.output/'runs.jsonl').open('x', buffering=1) as log:
        for record in records:
            data = (args.manifest.parent / record['image_path']).read_bytes()
            for level in args.level:
                row = {'object_id': record['object_id'], 'sample_id': record['sample_id'],
                       'source_sha256': record['image_sha256'], 'level': level}
                dish = client.post('/dishes', json={'name': record['category']})
                dish.raise_for_status()
                mime = 'image/png' if data.startswith(b'\x89PNG') else 'image/jpeg'
                start = time.monotonic()
                form = {'generation_level': level}
                if review:
                    form.update(segmentation_target=review['target'], plate_outline=json.dumps(review['outline']))
                    row['segmentation_target'] = review['target']
                response = client.post(f"/dishes/{dish.json()['id']}/image",
                                       files={'file': ('dish', data, mime)},
                                       data=form)
                row['http_status'] = response.status_code
                if response.status_code == 202:
                    job_id = response.json()['id']
                    result = process_one(store, provider, quick_look_python=args.research_python)
                    if not result or result['id'] != job_id:
                        raise RuntimeError('Unexpected queue activity in isolated store')
                    row.update(run_id=job_id, status=result['status'], error=result['error'])
                    if result['status'] == 'succeeded':
                        directory = store.root / job_id
                        row.update(glb_bytes=(directory/'model.glb').stat().st_size,
                                   usdz_available=(directory/'model.usdz').is_file(),
                                   metadata=json.loads((directory/'result.json').read_text()))
                else:
                    row.update(status='upload_rejected', error=response.json().get('detail'))
                row['elapsed_seconds'] = round(time.monotonic() - start, 3)
                log.write(json.dumps(row) + '\n')
                print(record['object_id'], level, row['status'], row['elapsed_seconds'], flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('manifest', 'output', 'runtime', 'assets', 'research-python'):
        parser.add_argument('--' + name, required=True, type=Path)
    parser.add_argument('--object', action='append', help='Exact object ID; defaults to the whole cohort')
    parser.add_argument('--review', type=Path, help='Reviewed target outline for exactly one selected L3 source')
    parser.add_argument('--level', choices=('triposr', 'preprocessing', 'segmentation'),
                        required=True, action='append')
    run(parser.parse_args())
