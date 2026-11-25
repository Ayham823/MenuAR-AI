"""Prepare a read-only release index from explicitly selected, licensed benchmark stores."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from uuid import UUID


def build_index(manifest, cohorts):
    records = json.loads(manifest.read_text())['records']
    by_sample = {r['sample_id']: r for r in records}
    runs = []
    for cohort in cohorts:
        protocol = json.loads((cohort/'cohort.json').read_text())
        if not re.fullmatch(r'commons-[a-z0-9-]+', cohort.name):
            raise ValueError('Use a dedicated licensed benchmark directory')
        for line in (cohort/'runs.jsonl').read_text().splitlines():
            row = json.loads(line)
            source = by_sample[row['sample_id']]
            if (source['license'] != 'CC0-1.0' or not source['source'].startswith('https://commons.wikimedia.org/wiki/File:')
                    or source['image_sha256'] != row['source_sha256'] or source['split'] != 'development'
                    or row['sample_id'] not in protocol['sample_ids']):
                raise ValueError('A matching cleared development source is required')
            entry = {k: row[k] for k in ('sample_id', 'object_id', 'source_sha256', 'level', 'status', 'elapsed_seconds')}
            entry.update(cohort=cohort.name, category=source['category'], credit=source['creator'],
                         source=source['source'], license=source['license'], error=row.get('error'),
                         dataset_version=protocol['dataset_version'])
            if row.get('run_id'):
                entry['run_id'] = str(UUID(row['run_id']))
            if row.get('segmentation_target'):
                entry['segmentation_target'] = row['segmentation_target']
            if row['status'] == 'succeeded':
                folder = cohort/'store'/entry['run_id']
                original = next(p for p in (folder/'original.jpg', folder/'original.png') if p.is_file())
                model_input = 'input.png' if row['level'] == 'triposr' else 'preprocessed.png'
                meta = json.loads((folder/'result.json').read_text())
                expected = {original.name: source['image_sha256'], model_input: meta['input_sha256'],
                            'model.glb': meta['mesh_sha256']}
                if meta.get('quick_look', {}).get('status') == 'succeeded':
                    expected['model.usdz'] = meta['quick_look']['sha256']
                if meta.get('mask_sha256'):
                    expected['mask.png'] = meta['mask_sha256']
                if meta.get('automatic_mask_sha256'):
                    expected['automatic-mask.png'] = meta['automatic_mask_sha256']
                for filename, digest in expected.items():
                    if sha256((folder/filename).read_bytes()).hexdigest() != digest:
                        raise ValueError('Evidence digest mismatch: ' + filename)
                entry.update(files=expected, model_input=model_input, original=original.name,
                             glb_bytes=row['glb_bytes'], faces=meta['faces'], vertices=meta['vertices'],
                             peak_rss_mib=meta['peak_rss_mib'], weights_sha256=meta['weights_sha256'])
            runs.append(entry)
    return {'schema_version': 1, 'physical_ar': 'pending', 'runs': runs}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('cohorts', type=Path, nargs='+')
    args = parser.parse_args()
    args.output.write_text(json.dumps(build_index(args.manifest, args.cohorts), indent=2) + '\n')
