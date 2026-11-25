"""Build public CC0 run pages from an explicit reviewed file-and-digest allowlist."""
from collections import defaultdict
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
import shutil
from uuid import UUID

import qrcode
from PIL import Image, ImageOps
import trimesh

from render_evidence import mesh_view


def write_food_benchmark(output, run_root, address, document):
    index = Path(__file__).resolve().parents[3] / 'docs/evidence/food-benchmark.json'
    rows = json.loads(index.read_text())['runs'] if index.is_file() else []
    groups = defaultdict(list)
    cameras = defaultdict(list)
    levels = {'triposr': 'L1', 'preprocessing': 'L2', 'segmentation': 'L3'}
    for row in rows:
        label = levels[row['level']]
        if row.get('segmentation_target'):
            label += ' · reviewed ' + row['segmentation_target'].replace('_', ' ')
        if row['status'] != 'succeeded':
            groups[row['object_id']].append(f'<p>{label} · {escape(row["status"])}</p>')
            continue
        run = str(UUID(row['run_id']))
        if not re.fullmatch(r'commons-[a-z0-9-]+', row['cohort']) or row['license'] != 'CC0-1.0':
            raise ValueError('Invalid public benchmark record')
        folder = run_root / row['cohort'] / 'store' / run
        name = f'food-{run}.html'
        caption = f'{label} · {row["faces"]:,} triangles · {row["elapsed_seconds"]:.1f} s'
        if not folder.is_dir():
            groups[row['object_id']].append(f'<p>{caption} · local assets unavailable</p>')
            continue
        prefix = f'assets/food-{run}-'
        for filename, digest in row['files'].items():
            if filename not in {'model.glb', 'model.usdz', 'original.jpg', 'original.png', 'input.png',
                                 'preprocessed.png', 'mask.png', 'automatic-mask.png'}:
                raise ValueError('Unsupported public artifact')
            source = folder / filename
            if source.is_symlink() or not source.is_file() or sha256(source.read_bytes()).hexdigest() != digest:
                raise ValueError(f'Public evidence failed verification for {run}/{filename}')
            if filename.startswith('model.') or filename.endswith('mask.png'):
                shutil.copyfile(source, output/(prefix + filename))
            else:
                with Image.open(source) as image:
                    preview = ImageOps.exif_transpose(image).convert('RGB')
                    preview.thumbnail((600, 600))
                    preview.save(output/(prefix + filename + '.jpg'), quality=85)
        model = prefix + 'model.glb'
        poster = prefix + 'poster.png'
        mesh_view(trimesh.load_mesh(output/model, process=False), (0, 2, 1)).save(output/poster)
        qr = prefix + 'qr.png'
        qrcode.make(address + name, box_size=5, border=4).save(output/qr)
        usdz = prefix + 'model.usdz' if 'model.usdz' in row['files'] else ''
        ios = f' ios-src="{usdz}"' if usdz else ''
        ar = (f'<p><a rel="ar" href="{usdz}"><img src="{poster}" width="64" alt=""> Open in iPhone AR</a></p>'
              if usdz else '')
        renderer = (f'<model-viewer camera-controls disable-pan ar ar-modes="webxr scene-viewer quick-look"'
                    f' src="{model}"{ios} poster="{poster}" alt="Generated {escape(row["category"])}">'
                    '<button slot="ar-button">Place on your table</button></model-viewer>')
        figures = ''.join(f'<figure><img src="{prefix}{row[field]}.jpg" alt="{label_text}">'
                          f'<figcaption>{label_text}</figcaption></figure>'
                          for field, label_text in [('original', 'Original photograph'), ('model_input', 'Model input')])
        mask = (f'<a href="{prefix}mask.png">Inspect foreground mask</a>' if 'mask.png' in row['files'] else '')
        if 'automatic-mask.png' in row['files']:
            mask += f' · <a href="{prefix}automatic-mask.png">Original automatic mask</a>'
        title = f'{row["category"].title()} · {label}'
        body = (f'<h1>{escape(title)}</h1><div class="split">{figures}</div>{mask}{renderer}{ar}'
                f'<p>{caption} · GLB {row["glb_bytes"]:,} bytes · peak runner RSS {row["peak_rss_mib"]:,.0f} MiB</p>'
                f'<p>Run <code>{run}</code>. Physical table placement is pending.</p>'
                f'<p><a href="{model}">Download GLB</a> · <a href="{escape(row["source"], quote=True)}">'
                f'Original source and license</a> · {escape(row["credit"])} · CC0</p>'
                f'<details><summary>Result QR</summary><img width="144" src="{qr}" alt="QR for this result"></details>'
                '<p><a href="food-benchmark.html">Compare food runs</a></p>')
        document(output, name, title, body, viewer=True)
        cameras[row['object_id']].append(f'<section><h2>{label}</h2>{renderer}<p>{caption}</p>'
                                         f'<a href="{name}">Input, mask and result QR</a></section>')
        groups[row['object_id']].append(f'<article><a href="{name}"><img loading="lazy" width="168" src="{poster}"'
                                          f' alt="{escape(title)}"><br>{caption}</a></article>')
    sections = []
    for key, group in groups.items():
        title = escape(key.removeprefix("commons-").replace("-", " ").title())
        compare = ''
        if len(cameras[key]) > 1:
            if not re.fullmatch(r'commons-[a-z0-9-]+', key):
                raise ValueError('Invalid benchmark object ID')
            page = f'food-compare-{key}.html'
            document(output, page, title, f'<h1>{title}</h1><label><input id="sync-cameras" type="checkbox" checked> '
                     'Link rotation and zoom</label><div class="split camera-comparison">'
                     + ''.join(cameras[key]) + '</div><p><a href="food-benchmark.html">All dishes</a></p>', viewer=True)
            compare = f'<p><a href="{page}">Compare levels in 3D</a></p>'
        sections.append(f'<section><h2>{title}</h2>{compare}<div class="gallery">{"".join(group)}</div></section>')
    document(output, 'food-benchmark.html', 'Licensed food comparisons',
             '<h1>Licensed food comparisons</h1><p>Compare the same photograph across model versions. '
             'Open a run for its original, model input, 3D viewer and AR package.</p>'
             + (''.join(sections) or '<p>No licensed comparison has been released in this build.</p>'))
