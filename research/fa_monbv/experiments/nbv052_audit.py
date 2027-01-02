"""Read-only inspection of an existing MenuAR pizza replay. No product imports."""
import argparse
import ast
import collections
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import re
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
KEYS = "random0 random1 random2 uniform mad support shape".split()
SECRET = re.compile(r"password|authorization|api.?key|secret|access.?token|bearer|cookie|private.?key", re.I)


def digest(p):
    with p.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def signature(x, path='$', depth=0):
    if depth >= 8:
        return ['  ' + path + ' (nested)']
    if isinstance(x, dict):
        result = []
        for key, value in x.items():
            if not SECRET.search(key):
                result.extend(signature(value, path + '.' + key, depth + 1))
        return result
    if isinstance(x, list):
        out = ['  ' + path + ' length=' + str(len(x))]
        if x:
            out += signature(x[0], path + '[0]', depth + 1)
        return out
    return ['  ' + path + ' ' + type(x).__name__]


def different(a, b, path='$'):
    if type(a) != type(b):
        return [path]
    if isinstance(a, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            if SECRET.search(k):
                continue
            q = path + '.' + k
            out += [q] if k not in a or k not in b else different(a[k], b[k], q)
        return out
    if isinstance(a, list):
        return [] if a == b else [path + '[]']
    return [] if a == b else [path]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('source', type=Path)
    src = ap.parse_args().source.resolve(strict=True)
    out = (ROOT / 'results' / 'nbv052' /
           datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')).resolve()
    if not src.is_dir() or out.is_relative_to(src):
        raise ValueError('Choose the original replay directory')
    lines = ['NBV-05.2 | Existing replay audit | no reconstruction']
    manifest = dict(stage='NBV-05.2', evidence='inventory only', python=platform.python_version(),
                    audit_sha256=digest(Path(__file__)), files={}, warnings=[])
    try:
        manifest['git_head'] = subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,
                        text=True,stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        manifest['git_head'] = None

    def read_info(p):
        if not p.is_file() or not p.resolve().is_relative_to(src):
            manifest['warnings'].append('missing or external: '+p.name)
            return None
        h = digest(p)
        manifest['files'][p.relative_to(src).as_posix()] = dict(bytes=p.stat().st_size,sha256=h)
        return h

    for name in ('colour', 'masks'):
        d = src/name
        files = [p for p in d.rglob('*') if p.is_file() and not p.is_symlink()] if d.is_dir() and d.resolve().is_relative_to(src) else []
        hashes = [h for p in files if (h := read_info(p))]
        counts = dict(collections.Counter(p.suffix.lower() for p in files))
        lines.append(f'{name} | files={len(hashes)} | distinct bytes={len(set(hashes))} | {counts}')
    for name in ('replay.py', 'inspect_mesh.py'):
        p = src/name
        if read_info(p):
            try:
                tree = ast.parse(p.read_text(encoding='utf-8-sig'))
                imports = sorted({n.module or '.' for n in ast.walk(tree) if isinstance(n,ast.ImportFrom)}
                                 | {a.name for n in ast.walk(tree) if isinstance(n,ast.Import) for a in n.names})
                lines.append(name+' imports: '+', '.join(imports))
            except (SyntaxError,UnicodeError) as e:
                manifest['warnings'].append(name+' '+type(e).__name__)
    read_info(src/'comparison.png')
    parsed = {}
    for key in KEYS:
        p = src/(key+'.json')
        if read_info(p):
            try:
                parsed[key] = json.loads(p.read_text(encoding='utf-8-sig'))
            except (ValueError,UnicodeError) as e:
                manifest['warnings'].append(p.name+' '+type(e).__name__)
        for ext in ('glb','jpg'):
            p = src/(key+'.'+ext)
            if read_info(p) and ext=='glb':
                with p.open('rb') as stream:
                    head = stream.read(12)
                if len(head)!=12 or struct.unpack('<4sII',head)!=(b'glTF',2,p.stat().st_size):
                    manifest['warnings'].append('Check GLB header: '+p.name)
    lines.append(f'Parsed reports: {len(parsed)}/7')
    for ext in ('glb','jpg','json'):
        a,b = [manifest['files'].get(k+'.'+ext) for k in ('support','shape')]
        lines.append('Support vs Shape .'+ext+': '+('unavailable' if not a or not b else
                     'identical bytes' if a==b else 'different bytes'))
    if 'support' in parsed and 'shape' in parsed:
        diffs = different(parsed['support'],parsed['shape'])
        lines.append('Different JSON fields (up to 20): '+str(diffs[:20]))
    if 'support' in parsed:
        schema = signature(parsed['support'])
        manifest['support_schema'] = schema
        lines += ['Support structure (up to 45 lines)'] + schema[:45]
    lines += ['Frame split, calibration independence and metric definitions: unverified.']
    lines += manifest['warnings']
    out.mkdir(parents=True,exist_ok=False)
    (out/'inventory.json').write_text(json.dumps(manifest,indent=2),encoding='utf8')
    (out/'audit.txt').write_text('\n'.join(lines)+'\n',encoding='utf8')
    print(*lines,sep='\n')
    print('Local output:',out)


if __name__ == '__main__':
    main()
