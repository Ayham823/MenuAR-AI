"""Build a portable, read-only showcase from recorded MenuAR experiments."""

import argparse
from dataclasses import dataclass
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
import shutil
from statistics import mean
import sys
from urllib.parse import urlsplit

import qrcode
import trimesh
from PIL import Image

CONTROL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CONTROL))
from render_evidence import chart, mesh_view

REPO = 'https://github.com/Ayham823/MenuAR-AI'
RESEARCH = f'{REPO}/blob/13bf5d2f3c913c866a25279f2d2cc9e5cb27b90f'
UPSTREAM = 'https://github.com/VAST-AI-Research/TripoSR'


@dataclass
class Exhibit:
    key: str
    label: str
    title: str
    summary: str
    inputs: list[tuple[str, str]]
    poster: str
    metadata: list[tuple[str, str]]
    steps: list[str]
    finding: str
    sources: list[tuple[str, str]]
    model: str | None = None


def image(path, label, **attrs):
    attributes = ' '.join(f'{key}="{escape(value, quote=True)}"' for key, value in attrs.items())
    return f'<img src="{escape(path, quote=True)}" alt="{escape(label, quote=True)}" {attributes}>'


def link(path, label, css=''):
    return f'<a class="{css}" href="{escape(path, quote=True)}">{escape(label)}</a>'


def document(output, filename, title, body, *, viewer=False):
    template = Path(__file__).with_name('showcase.html').read_text(encoding='utf-8')
    script = ('<script type="module" src="https://unpkg.com/@google/model-viewer@4.4.0/dist/model-viewer.min.js"></script>'
              if viewer else '')
    values = {'title': escape(title), 'body': body, 'viewer': script}
    page = re.sub(r'\{\{(\w+)\}\}', lambda match: values[match[1]], template)
    (output / filename).write_text(page, encoding='utf-8')


def model_exhibit(key, run_dir, original, actual_input, assets):
    run = json.loads((run_dir / 'result.json').read_text(encoding='utf-8'))
    model = run_dir / 'model.glb'
    for path, field in ((model, 'mesh_sha256'), (actual_input, 'input_sha256')):
        if sha256(path.read_bytes()).hexdigest() != run[field]:
            raise ValueError(f'{key}: digest mismatch for {path.name}')
    model_name = f'assets/{key}.glb'
    shutil.copyfile(model, assets.parent / model_name)
    poster = f'assets/{key}.png'
    mesh_view(trimesh.load_mesh(model, process=False), (0, 2, 1)).save(assets.parent / poster)
    normalized = actual_input != original
    processed = f'assets/{key}-input.png'
    with Image.open(actual_input) as source:
        rgba = source.convert('RGBA')
        background = Image.new('RGBA', rgba.size, (128, 128, 128, 255))
        Image.alpha_composite(background, rgba).convert('RGB').save(assets.parent / processed)
    inputs = [('assets/original.png', 'Original upstream image'),
              (processed, 'RGB input reproduced from the recorded preprocessing')]
    return Exhibit(
        key=key, label='Image preprocessing' if normalized else 'Original image reconstruction',
        title='Burger after image preprocessing' if normalized else 'Burger from one image',
        summary='Pretrained TripoSR reconstruction with vertex colors.',
        inputs=inputs, poster=poster, model=model_name,
        metadata=[
            ('Provider', run['provider']), ('Compute', f'{run["device"].upper()} · {run["threads"]} threads'),
            ('PyTorch', run['torch']), ('Mesh', f'{run["vertices"]:,} vertices · {run["faces"]:,} triangles'),
            ('GLB', f'{model.stat().st_size:,} bytes'), ('Runner time', f'{run["elapsed_seconds"]:.2f} s'),
            ('Peak memory', f'{run["peak_rss_mib"]:,.1f} MiB'),
            ('Checkpoint SHA-256', run['weights_sha256']), ('Input SHA-256', run['input_sha256']),
            ('Output SHA-256', run['mesh_sha256']),
        ],
        steps=(['Applied alpha crop, aspect-preserving resize and transparent padding to a 512-pixel canvas.']
               if normalized else ['Loaded the pinned upstream burger example as the input.'])
              + ['Composited transparency over neutral gray and passed RGB to pretrained TripoSR.',
                 f'Extracted the mesh at resolution {run["resolution"]} and exported GLB with vertex colors.'],
        finding=('This changed the mesh relative to the baseline. A paired calibrated reference would be needed to compare quality.'
                 if normalized else 'The model reconstructed the form from one view. The mesh includes coarse surfaces and plate geometry.'),
        sources=[('Official input', f'{UPSTREAM}/blob/{run["source_commit"]}/examples/hamburger.png'),
                 ('Runner code', f'{RESEARCH}/ai/triposr_cpu.py'),
                 ('Run record', f'{RESEARCH}/docs/evidence/phase15/e2-preprocessing.json' if normalized else
                  f'{RESEARCH}/docs/evidence/phase11/triposr-inference.json'),
                 ('GitHub work item', f'{REPO}/issues/{83 if normalized else 74}')],
    )


def pilot_exhibit(pilot_file, assets):
    pilot = json.loads(pilot_file.read_text(encoding='utf-8'))
    chart(pilot, assets / 'faar.png', labels=('Original', 'Uniform', 'Balanced', 'Adaptive'))
    config = pilot['config']
    metrics = [('Original point MSE', f'{pilot["E0-development"]["point_mean"]:.5f}')]
    for arm, name in (('E1', 'Uniform'), ('E1-F', 'Adaptive + balanced'), ('E3', 'Adaptive only')):
        values = [row['validation']['point_mean'] for row in pilot['arms'] if row['arm'] == f'{arm}-development']
        metrics.append((f'{name} point MSE', f'{mean(values):.5f}'))
    return Exhibit(
        key='faar-pilot', label='Adaptive sampling experiment',
        title='Adaptive sampling on a synthetic target',
        summary='Measured validation point MSE for the original decoder and three training arms.',
        inputs=[('assets/original.png', 'Conditioning image used to build the shared latent')],
        poster='assets/faar.png',
        metadata=[('Target', pilot['supervision']), ('Runtime', pilot['torch']),
                  ('Seeds', ', '.join(map(str, config['seeds']))), ('Steps per run', str(config['steps'])),
                  ('Measured training runs', str(len(pilot['arms']))),
                  ('Training points', f'{config["train_points"]:,}'),
                  ('Validation points', f'{config["validation_points"]:,}'), *metrics],
        steps=['Encoded the upstream fixture once and held the latent fixed.',
               'Used a synthetic sphere target with fixed train and validation point pools.',
               'Compared uniform sampling, adaptive sampling with balancing, and adaptive sampling without balancing.'],
        finding='The plotted error measures the synthetic sphere task. Food reconstruction quality requires a separate calibrated food experiment.',
        sources=[('Experiment settings', f'{RESEARCH}/docs/research/EXPERIMENT_PROTOCOL.md'),
                 ('Measured pilot report', f'{RESEARCH}/docs/evidence/phase15/development-decoder-pilot.json'),
                 ('GitHub work item', f'{REPO}/issues/57')],
    )


def show_model(exhibit):
    return (f'<model-viewer camera-controls touch-action="pan-y" src="{exhibit.model}" '
            f'style="--result-poster: url({exhibit.poster})" '
            f'poster="{exhibit.poster}" alt="{escape(exhibit.title, quote=True)}"></model-viewer>'
            + '<p>' + link(exhibit.poster, 'Open rendered still') + ' · '
            + link(exhibit.model, 'Download GLB') + '</p>')


def photo(path, label):
    return '<figure>' + image(path, label) + f'<figcaption>{escape(label)}</figcaption></figure>'


def write_comparison(output, exhibits):
    panels = []
    for exhibit in exhibits:
        measurements = dict(exhibit.metadata)
        summary = ' · '.join(measurements[name] for name in ('Mesh', 'GLB', 'Runner time'))
        panels.append(f'<section><h2>{escape(exhibit.label)}</h2>{show_model(exhibit)}'
                      f'<p>{escape(summary)}</p><p>{link(exhibit.key + ".html", "Open recorded run")}</p></section>')
    body = ('<div class="hero"><h1>Compare reconstructions</h1><p>The same upstream image and '
            'pretrained checkpoint, with two input treatments.</p></div>'
            '<div class="split">' + ''.join(panels) + '</div><p>Geometry, size and time describe '
            'the recorded runs. Estimating reconstruction quality requires a calibrated reference.</p>')
    document(output, 'compare.html', 'Compare reconstructions', body, viewer=True)


def write_exhibit(output, exhibit, address):
    filename = exhibit.key + '.html'
    qr_path = f'assets/{exhibit.key}-qr.png'
    qrcode.make(address + filename, box_size=7, border=4).save(output / qr_path)
    if exhibit.model:
        original, processed = exhibit.inputs
        progression = (f'<div class="progression"><section><h2>Original</h2>{photo(*original)}</section>'
                       f'<section><h2>Processed</h2>{photo(*processed)}</section>'
                       f'<section><h2>3D Result</h2>{show_model(exhibit)}</section></div>'
                       f'<p>{link("compare.html", "Compare both reconstructions")}</p>')
    else:
        photos = ''.join(photo(*item) for item in exhibit.inputs)
        result = image(exhibit.poster, 'Synthetic validation point MSE chart')
        progression = (f'<div class="split"><section><h2>Conditioning image</h2>{photos}</section>'
                       f'<section><h2>Measured result</h2>{result}</section></div>')
    rows = ''.join(f'<dt>{escape(key)}</dt><dd>{escape(value)}</dd>' for key, value in exhibit.metadata)
    steps = ''.join(f'<li>{escape(step)}</li>' for step in exhibit.steps)
    sources = ' · '.join(link(url, label) for label, url in exhibit.sources)
    body = (f'<div class="hero"><p class="tag">{escape(exhibit.label)}</p><h1>{escape(exhibit.title)}</h1>'
            f'<p>{escape(exhibit.summary)}</p></div>{progression}'
            f'<div class="detail"><section><h2>How we produced it</h2><ol>{steps}</ol>'
            f'<p>{escape(exhibit.finding)}</p><p>{sources}</p></section>'
            f'<section class="qr"><h2>Open this result on a phone</h2>{image(qr_path, "QR for " + exhibit.title)}'
            f'<p>{link(address + filename, "Open this result")} · {link(qr_path, "Save the QR")}</p></section></div>'
            f'<section><h2>Recorded run</h2><dl>{rows}</dl></section>')
    document(output, filename, exhibit.title, body, viewer=bool(exhibit.model))


def build(run_root, output, base_url):
    parts = urlsplit(base_url)
    if (parts.scheme not in ('http', 'https') or not parts.hostname or parts.username is not None
            or parts.query or parts.fragment or any(ch.isspace() or ch in '\\?#' for ch in base_url)):
        raise ValueError('Use a clean HTTP(S) URL for the presentation directory')
    address = base_url.rstrip('/') + '/'
    assets = output / 'assets'
    output.mkdir(parents=True, exist_ok=False)
    assets.mkdir()
    original = run_root / 'phase11/TripoSR/examples/hamburger.png'
    shutil.copyfile(original, assets / 'original.png')
    exhibits = [
        model_exhibit('triposr-cpu', run_root / 'phase11/hamburger-run', original, original, assets),
        model_exhibit('triposr-preprocessed', run_root / 'phase17-e2/normalized-run', original,
                      run_root / 'phase17-e2/normalized.png', assets),
        pilot_exhibit(run_root / 'phase15-decoder-run-v1/report.json', assets),
    ]
    cards = []
    for exhibit in exhibits:
        write_exhibit(output, exhibit, address)
        filename = exhibit.key + '.html'
        cards.append(f'<article>{link(filename, exhibit.title, "card-title")}'
                     f'<p class="tag">{escape(exhibit.label)}</p>{image(exhibit.poster, exhibit.title)}'
                     f'<p>{escape(exhibit.summary)}</p><div class="card-actions">'
                     f'{link(filename, "View evidence", "button")}</div></article>')
    body = ('<div class="hero"><p class="tag">Development evidence</p><h1>From input to result</h1>'
            '<p>Original images, reconstruction results and recorded experiments from MenuAR AI.</p></div>'
            '<div class="gallery">' + ''.join(cards) + '</div>'
            f'<section><h2>Compare results</h2><p>{link("compare.html", "Open both reconstructions side by side")}'
            '</p></section><section><h2>QR and AR device evidence</h2>'
            '<p>Desktop menu and QR verification are recorded. Device AR videos are awaiting physical device tests.</p>'
            f'<p>{link(f"{REPO}/pull/136", "Desktop menu and QR evidence")} · '
            f'{link(f"{REPO}/issues/79", "iPhone test record")} · {link(f"{REPO}/issues/78", "Android test record")}</p>'
            f'</section><p class="source">{link(f"{REPO}/pull/138", "Project tracking and evidence criteria")}</p>')
    document(output, 'index.html', 'Project showcase', body)
    write_comparison(output, [exhibit for exhibit in exhibits if exhibit.model])
    (output / 'triposr-e2.html').write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta http-equiv="refresh" content="0; url=triposr-preprocessed.html">'
        '<title>Burger after image preprocessing</title>'
        '<a href="triposr-preprocessed.html">Open the processed image result</a></html>',
        encoding='utf-8',
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-root', type=Path, required=True, help='MenuAR .local development artifact directory')
    parser.add_argument('--output', type=Path, required=True, help='A new directory for the static gallery')
    parser.add_argument('--base-url', required=True, help='The actual gallery URL encoded in result QR images')
    args = parser.parse_args()
    build(args.run_root, args.output, args.base_url)
    print(args.output.resolve())


if __name__ == '__main__':
    main()
