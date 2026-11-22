"""Validate the paths and display metadata for saved reconstruction exhibits."""

import json
from pathlib import Path
import re
from urllib.parse import urlsplit


RESERVED = {'index', 'results', 'tools', 'ar', 'compare', 'registry', 'presentation',
            'phone-checks', 'research', 'failure-analysis', 'quality', 'supervisor',
            'releases', 'faar-pilot', 'triposr-e2', 'development-evidence',
            'ai-levels', 'my-generations', 'research-results'}


def run_path(root, value):
    path = (root / value).resolve()
    if Path(value).is_absolute() or not path.is_relative_to(root.resolve()) or not path.exists():
        raise ValueError(f'Run path must exist under the run root: {value}')
    return path


def load_catalog(root, path, *, extra_exhibit=None):
    catalog = json.loads(path.read_text(encoding='utf-8'))
    if extra_exhibit is not None:
        catalog['reconstructions'].append(json.loads(extra_exhibit.read_text(encoding='utf-8')))
    seen = set()
    for row in catalog['reconstructions']:
        key = row['key']
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', key) or key in RESERVED or key in seen:
            raise ValueError(f'Duplicate or invalid result address: {key}')
        seen.add(key)
        for field in ('run_dir', 'original', 'input'):
            row[field] = run_path(root, row[field])
        for field in ('source_url', 'record_url'):
            url = urlsplit(row[field])
            if url.scheme != 'https' or not url.hostname or url.username is not None:
                raise ValueError(f'{key} needs a valid HTTPS {field}')
        if type(row['work_item']) is not int or row['work_item'] < 1:
            raise ValueError(f'{key} needs a GitHub issue number')
    pair = catalog['comparison']
    if len(pair) != 2 or len(set(pair)) != 2 or not set(pair) <= seen:
        raise ValueError('Comparison must name two saved reconstructions')
    if {'triposr-cpu', 'triposr-preprocessed'} - seen:
        raise ValueError('Keep both recorded burger results in the catalog')
    catalog['sampling_report'] = run_path(root, catalog['sampling_report'])
    return catalog
