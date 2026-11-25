"""Build a portable, read-only showcase from recorded MenuAR experiments."""

import argparse
from dataclasses import dataclass
from html import escape
import json
from pathlib import Path
import re
import shutil
from statistics import mean
import subprocess
import sys
from urllib.parse import urlsplit

import qrcode
import trimesh
from PIL import Image

CONTROL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CONTROL))
sys.path.insert(0, str(CONTROL.parents[1]))
from ai.level_registry import LEVELS, segmentation_configured
from render_evidence import chart, mesh_view
from review_evidence import digest, load_reviews, matching_review
from development_evidence import write_development_evidence
from research_pages import write_release, write_research
from exhibit_catalog import load_catalog
from food_benchmark import write_food_benchmark
from showcase_layout import navigation, upload_comparison, write_entry_pages

REPO = 'https://github.com/Ayham823/MenuAR-AI'
RESEARCH = f'{REPO}/blob/13bf5d2f3c913c866a25279f2d2cc9e5cb27b90f'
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
    phone_checks: tuple[str, ...]
    sources: list[tuple[str, str]]
    run_sha256: str
    model_version: str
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
    values = {'title': escape(title), 'body': body, 'viewer': script,
              'site_navigation': navigation(filename)}
    page = re.sub(r'\{\{(\w+)\}\}', lambda match: values[match[1]], template)
    (output / filename).write_text(page, encoding='utf-8')


def model_exhibit(spec, assets):
    key, run_dir = spec['key'], spec['run_dir']
    original, actual_input = spec['original'], spec['input']
    record = run_dir / 'result.json'
    run = json.loads(record.read_text(encoding='utf-8'))
    model = run_dir / 'model.glb'
    for path, field in ((model, 'mesh_sha256'), (actual_input, 'input_sha256')):
        if digest(path) != run[field]:
            raise ValueError(f'{key}: digest mismatch for {path.name}')
    model_name = f'assets/{key}.glb'
    shutil.copyfile(model, assets.parent / model_name)
    poster = f'assets/{key}.png'
    mesh_view(trimesh.load_mesh(model, process=False), (0, 2, 1)).save(assets.parent / poster)
    original_file = f'assets/{key}-original.png'
    with Image.open(original) as source:
        source.convert('RGBA').save(assets.parent / original_file)
    processed = f'assets/{key}-input.png'
    with Image.open(actual_input) as source:
        rgba = source.convert('RGBA')
        background = Image.new('RGBA', rgba.size, (128, 128, 128, 255))
        Image.alpha_composite(background, rgba).convert('RGB').save(assets.parent / processed)
    inputs = [(original_file, 'Original image'),
              (processed, 'RGB input reproduced from the recorded preprocessing')]
    return Exhibit(
        key=key, label=spec['label'], title=spec['title'],
        summary='Pretrained TripoSR reconstruction with vertex colors.',
        inputs=inputs, poster=poster, model=model_name, run_sha256=digest(record),
        model_version=run['weights_sha256'],
        metadata=[
            ('Provider', run['provider']), ('Compute', f'{run["device"].upper()} · {run["threads"]} threads'),
            ('PyTorch', run['torch']), ('Mesh', f'{run["vertices"]:,} vertices · {run["faces"]:,} triangles'),
            ('GLB', f'{model.stat().st_size:,} bytes'), ('Runner time', f'{run["elapsed_seconds"]:.2f} s'),
            ('Peak memory', f'{run["peak_rss_mib"]:,.1f} MiB'),
            ('Source commit', run['source_commit']), ('Runner commit', RESEARCH.rsplit('/', 1)[1]),
            ('Data version', spec['data_version']),
            ('Seed', 'No seed recorded for this inference run'),
            ('Mesh resolution', str(run['resolution'])), ('Model configuration SHA-256', run['config_sha256']),
            ('Checkpoint SHA-256', run['weights_sha256']), ('Input SHA-256', run['input_sha256']),
            ('Output SHA-256', run['mesh_sha256']),
        ],
        steps=[spec['input_step'], 'Composited transparency over neutral gray and passed RGB to pretrained TripoSR.',
               f'Extracted the mesh at resolution {run["resolution"]} and exported GLB with vertex colors.'],
        finding=spec['finding'],
        phone_checks=(
            'Confirm the original and processed images load. Swipe the Before / After slider in both directions.',
            'Swipe across the 3D model and pinch to zoom. Capture the model with the 3D Result label visible.',
        ),
        sources=[('Input source', spec['source_url']),
                 ('Runner code', f'{RESEARCH}/ai/triposr_cpu.py'),
                 ('Run record', spec['record_url']),
                 ('GitHub work item', f'{REPO}/issues/{spec["work_item"]}')],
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
        poster='assets/faar.png', run_sha256=digest(pilot_file),
        model_version=pilot['input_sha256']['upstream_weights'],
        metadata=[('Target', pilot['supervision']), ('Runtime', pilot['torch']),
                  ('Source commit', pilot['source_commit']), ('Runner commit', RESEARCH.rsplit('/', 1)[1]),
                  ('Data version', 'Analytic sphere from the recorded development configuration'),
                  ('Data seed', str(config['data_seed'])),
                  ('Pilot configuration SHA-256', pilot['input_sha256']['pilot_config']),
                  ('Latent SHA-256', pilot['input_sha256']['latent']),
                  ('Seeds', ', '.join(map(str, config['seeds']))), ('Steps per run', str(config['steps'])),
                  ('Measured training runs', str(len(pilot['arms']))),
                  ('Training points', f'{config["train_points"]:,}'),
                  ('Validation points', f'{config["validation_points"]:,}'), *metrics],
        steps=['Encoded the upstream fixture once and held the latent fixed.',
               'Used a synthetic sphere target with fixed train and validation point pools.',
               'Compared uniform sampling, adaptive sampling with balancing, and adaptive sampling without balancing.'],
        finding='The plotted error measures the synthetic sphere task. Food reconstruction quality requires a separate calibrated food experiment.',
        phone_checks=(
            'Confirm the full measured chart loads and all four bar labels are visible.',
            'Capture the chart with the synthetic target caption and the reported values visible.',
        ),
        sources=[('Experiment settings', f'{RESEARCH}/docs/research/EXPERIMENT_PROTOCOL.md'),
                 ('Measured pilot report', f'{RESEARCH}/docs/evidence/phase15/development-decoder-pilot.json'),
                 ('GitHub work item', f'{REPO}/issues/57')],
    )


def show_model(exhibit):
    return (f'<model-viewer camera-controls disable-pan touch-action="pan-y" src="{exhibit.model}" '
            'orientation="0deg -90deg 0deg" camera-orbit="180deg 75deg auto" '
            'shadow-intensity="0.8" shadow-softness="0.8" '
            f'style="--result-poster: url({exhibit.poster})" '
            f'poster="{exhibit.poster}" alt="{escape(exhibit.title, quote=True)}"></model-viewer>'
            + '<p>' + link(exhibit.poster, 'Open rendered still') + ' · '
            + link(exhibit.model, 'Download GLB') + '</p>')


def photo(path, label):
    return '<figure>' + image(path, label) + f'<figcaption>{escape(label)}</figcaption></figure>'


def write_comparison(output, exhibits, *, has_upload=False):
    panels = []
    for exhibit in exhibits:
        measurements = dict(exhibit.metadata)
        summary = ' · '.join(measurements[name] for name in ('Mesh', 'GLB', 'Runner time'))
        photos = ''.join(photo(path, label) for path, label in exhibit.inputs)
        result = exhibit.key + '.html'
        ar = link(result + '#ar', 'View in AR') if exhibit.key == 'triposr-cpu' and (output / 'assets/burger.usdz').is_file() else ''
        panels.append(f'<section><h2>{escape(exhibit.label)}</h2>{photos}{show_model(exhibit)}'
                      f'<p>{escape(summary)}</p><p>{link(result, "Open recorded run")} · '
                      + link(result + '#result-qr', 'Result QR') + f'</p>{ar}</section>')
    keys = ('Mesh', 'GLB', 'Runner time', 'Peak memory')
    comparison = ''.join(f'<tr><th scope="row">{escape(key)}</th>'
                         + ''.join(f'<td>{escape(dict(run.metadata)[key])}</td>' for run in exhibits)
                         + '</tr>' for key in keys)
    compare_headers = ''.join(f'<th scope="col">{escape(run.label)}</th>' for run in exhibits)
    body = ('<h2>Recorded reference runs</h2><label class="control"><input type="checkbox" id="sync-cameras" checked> '
            'Link rotation and zoom</label><div class="split camera-comparison">'
            + ''.join(panels) + '</div><section><h2>Measured comparison</h2><table>'
            '<thead><tr><th scope="col">Measure</th>' + compare_headers + '</tr></thead><tbody>' + comparison
            + '</tbody></table><p>Geometry, size and time describe the recorded runs. Estimating '
            'reconstruction quality requires a calibrated reference.</p></section>')
    private = upload_comparison() if has_upload else ''
    ar_link = link('triposr-cpu.html#ar', 'Try the saved burger in AR') if (output / 'assets/burger.usdz').is_file() else ''
    document(output, 'compare.html', 'Compare & AR', '<div class="hero"><h1>Compare &amp; AR</h1></div>'
             + private + body + f'<p>{ar_link}</p><p>' + link('quality.html', 'Quality measurements') + ' · '
             + link('food-benchmark.html', 'Food benchmark') + ' · '
             + link('failure-analysis.html', 'Failure analysis') + ' · ' + link('phone-checks.html', 'Device checks')
             + '</p>', viewer=True)


def status(exhibit, reviews):
    review = matching_review(exhibit.key, exhibit.run_sha256, reviews)
    if review:
        return 'Reviewed · ' + link(review['review_url'], review['reviewer'])
    return 'Review pending'


def write_registry(output, exhibits, reviews, pilot_file):
    rows = []
    for exhibit in exhibits:
        version = escape(exhibit.model_version)
        result = dict(exhibit.metadata).get('Mesh') or dict(exhibit.metadata)['Adaptive + balanced point MSE'] + ' synthetic point MSE'
        rows.append(f'<tr><th scope="row">{link(exhibit.key + ".html", exhibit.title)}</th>'
                    f'<td><code title="{version}">{version[:12]}</code></td>'
                    f'<td>{escape(result)}</td><td>{status(exhibit, reviews)}</td></tr>')
    pilot = json.loads(pilot_file.read_text(encoding='utf-8'))
    names = {'E1-development': 'Uniform sampling', 'E1-F-development': 'Adaptive + balanced',
             'E3-development': 'Adaptive only'}
    runs = ''.join(f'<tr><th scope="row">{names[run["arm"]]}</th><td>{run["seed"]}</td>'
                   f'<td><code title="{escape(run["checkpoint_sha256"])}">{escape(run["checkpoint_sha256"][:12])}</code></td>'
                   f'<td>{run["validation"]["point_mean"]:.5f}</td></tr>' for run in pilot['arms'])
    body = ('<div class="hero"><h1>AI Model Registry</h1><p>Track the pretrained checkpoint and observed '
            'outputs. The two reconstructions share one checkpoint with different inputs.</p></div>'
            '<section><table><thead><tr><th>Experiment</th><th>Starting checkpoint</th>'
            '<th>Recorded result</th><th>Evidence review</th></tr></thead><tbody>'
            + ''.join(rows) + '</tbody></table></section><section><h2>Recorded decoder pilot checkpoints</h2>'
            '<p>Development checkpoints on the synthetic sphere. '
            + link('faar-pilot.html', 'Open the full experiment record') + '</p><table><thead><tr>'
            '<th>Sampling</th><th>Seed</th><th>Checkpoint</th><th>Synthetic point MSE</th>'
            '</tr></thead><tbody>' + runs + '</tbody></table></section>')
    document(output, 'registry.html', 'AI Model Registry', body)


def write_deck(output, exhibits, reviews):
    toggles, slides = [], []
    for exhibit in exhibits:
        reviewed = bool(matching_review(exhibit.key, exhibit.run_sha256, reviews))
        state = 'yes' if reviewed else 'no'
        hidden = '' if reviewed else ' hidden'
        target = f'slide-{exhibit.key}'
        toggles.append(f'<label{hidden}><input type="checkbox" checked data-slide="{target}" '
                       f'data-reviewed="{state}"> {escape(exhibit.title)}</label>')
        originals = ''.join(photo(*item) for item in exhibit.inputs)
        deck_metrics = [(key, value) for key, value in exhibit.metadata
                        if key in ('Mesh', 'GLB', 'Runner time', 'Peak memory', 'Seeds') or key.endswith('point MSE')]
        slides.append(f'<article class="slide" id="{target}"{hidden}><h2>{escape(exhibit.title)}</h2>'
                      f'<p>{status(exhibit, reviews)}</p><div class="split"><div>{originals}</div><div>'
                      f'{image(exhibit.poster, exhibit.title)}<p>'
                      + ' · '.join(f'{escape(key)}: {escape(value)}' for key, value in deck_metrics)
                      + f'</p></div></div><p>{link(exhibit.key + ".html", "Experiment and evidence")}</p></article>')
    empty = ' hidden' if any(matching_review(e.key, e.run_sha256, reviews) for e in exhibits) else ''
    body = ('<div class="hero"><h1>Final Presentation Builder</h1>'
            '<p>Select reviewed evidence to print a presentation or save it as PDF.</p></div>'
            '<div class="deck"><section class="deck-controls">'
            '<label><input id="include-drafts" type="checkbox"> Include results pending review in a draft</label>'
            + ''.join(toggles) + '<button type="button" class="button" id="print-deck">Print / save PDF</button>'
            + f'<p id="deck-empty"{empty}>No selected results with the current review filter.</p></section>'
            + ''.join(slides) + '</div>')
    document(output, 'presentation.html', 'Final Presentation Builder', body)


def phone_steps(exhibit):
    return '<ol>' + ''.join(f'<li>{escape(step)}</li>' for step in exhibit.phone_checks) + '</ol>'


def write_phone_checklist(output, exhibits):
    checks = ''.join(f'<section><h2>{link(exhibit.key + ".html", exhibit.title)}</h2>'
                     f'{phone_steps(exhibit)}</section>' for exhibit in exhibits)
    body = ('<div class="hero"><h1>Check the evidence on a phone</h1>'
            '<p>Open each result on the phone, or scan its QR from a computer display. '
            'Capture one screenshot per result and send it with the result name, device and browser version.</p></div>'
            + checks + '<section><h2>Record a problem where it appears</h2>'
            '<p>Capture the screen showing any blank panel, missing control or error. '
            'Desktop verification and phone observations are recorded separately.</p></section>')
    document(output, 'phone-checks.html', 'Phone evidence checklist', body)


def write_quicklook(output, exhibit, address):
    qr_path = 'assets/iphone-ar-qr.png'
    qrcode.make(address + 'ar.html', box_size=7, border=4).save(output / qr_path)
    target = exhibit.key + '.html#ar'
    (output / 'ar.html').write_text(
        f'<!doctype html><html lang="en"><meta charset="utf-8"><title>View in AR</title>'
        f'<meta http-equiv="refresh" content="0; url={target}">'
        f'{link(target, "Open the AR section in Results")}</html>', encoding='utf-8',
    )


def write_exhibit(output, exhibit, address, reviews, *, ar_asset=None):
    filename = exhibit.key + '.html'
    qr_path = f'assets/{exhibit.key}-qr.png'
    qrcode.make(address + filename, box_size=7, border=4).save(output / qr_path)
    ar = ''
    if ar_asset:
        ar = ('<section id="ar"><h2>View in AR</h2>'
              '<p>In Safari on iPhone, tap the model image to open Quick Look.</p>'
              f'<a class="quick-look" rel="ar" href="{ar_asset}">'
              + image(exhibit.poster, 'Open the burger in augmented reality')
              + '</a><p>' + link('#result-qr', 'Open this result on your phone') + '</p></section>')
    if exhibit.model:
        original, processed = exhibit.inputs
        progression = (f'<div class="progression"><section><h2>Original</h2>{photo(*original)}</section>'
                       f'<section><h2>Processed</h2>{photo(*processed)}</section>'
                       f'<section><h2>3D Result</h2>{show_model(exhibit)}</section></div>{ar}'
                       '<section class="image-slider"><h2>Before / after</h2>'
                       f'<div class="slider-images">{image(*original)}'
                       f'<div class="after">{image(*processed)}</div></div>'
                       '<label>Reveal processed image <input type="range" min="0" max="100" value="50"></label></section>'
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
            f'<section id="result-qr" class="qr"><h2>Open this result on a phone</h2>{image(qr_path, "QR for " + exhibit.title)}'
            f'<p>{link(address + filename, "Open this result")} · {link(qr_path, "Save the QR")}</p>'
            f'<h3>What to capture</h3>{phone_steps(exhibit)}</section></div>'
            f'<section><h2>Recorded run</h2><p>{status(exhibit, reviews)}</p>'
            f'<dl>{rows}<dt>Run record SHA-256</dt><dd>{exhibit.run_sha256}</dd></dl></section>')
    document(output, filename, exhibit.title, body, viewer=bool(exhibit.model))


def build(run_root, output, base_url, reviews, archive=None, quick_look=False, *,
          with_upload=False, extra_exhibit=None):
    parts = urlsplit(base_url)
    if (parts.scheme not in ('http', 'https') or not parts.hostname or parts.username is not None
            or parts.query or parts.fragment or any(ch.isspace() or ch in '\\?#' for ch in base_url)):
        raise ValueError('Use a clean HTTP(S) URL for the presentation directory')
    address = base_url.rstrip('/') + '/'
    if archive is not None and archive.resolve().is_relative_to(output.resolve()):
        raise ValueError('Keep the optional archive outside the showcase directory')
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=CONTROL,
                                     encoding='utf-8', timeout=5).strip()
    catalog = load_catalog(run_root, Path(__file__).with_name('exhibits.json'), extra_exhibit=extra_exhibit)
    assets = output / 'assets'
    output.mkdir(parents=True, exist_ok=False)
    assets.mkdir()
    for name in ('showcase.js', 'showcase.css'):
        shutil.copyfile(Path(__file__).with_name(name), assets / name)
    for number, target in enumerate(
        ('ai/triposr', 'ai/preprocessing') if with_upload else ('triposr-cpu.html', 'triposr-preprocessed.html'), 1
    ):
        qrcode.make(address + target, box_size=7, border=4).save(assets / f'level-{number}-qr.png')
    segmentation_enabled = with_upload and segmentation_configured()
    if segmentation_enabled:
        qrcode.make(address + 'ai/segmentation', box_size=7, border=4).save(assets / 'level-3-qr.png')
    for key, _, _ in LEVELS:
        qrcode.make(f'{address}level-{key}.html', box_size=7, border=4).save(assets / f'level-{key}-qr.png')
    exhibits = [model_exhibit(spec, assets) for spec in catalog['reconstructions']]
    by_key = {exhibit.key: exhibit for exhibit in exhibits}
    baseline = by_key['triposr-cpu']
    shutil.copyfile(output / baseline.inputs[0][0], assets / 'original.png')
    pilot_file = catalog['sampling_report']
    exhibits.append(pilot_exhibit(pilot_file, assets))
    ar_assets = {}
    if quick_look:
        from export_quicklook import export_quicklook
        export_quicklook(output / baseline.model, assets / 'burger.usdz',
                         dict(baseline.metadata)['Output SHA-256'])
        write_quicklook(output, baseline, address)
        ar_assets[baseline.key] = 'assets/burger.usdz'
        if extra_exhibit is not None:
            run = catalog['reconstructions'][-1]
            package = (run['run_dir'] / 'model.usdz').resolve()
            record = json.loads((run['run_dir'] / 'result.json').read_text(encoding='utf-8'))
            quick_look_record = record.get('quick_look', {})
            if (not package.is_relative_to(run['run_dir']) or quick_look_record.get('status') != 'succeeded'
                    or digest(package) != quick_look_record.get('sha256')):
                raise ValueError('The extra exhibit must match a verified Quick Look package')
            ar_asset = f'assets/{run["key"]}.usdz'
            shutil.copyfile(package, output / ar_asset)
            ar_assets[run['key']] = ar_asset
    cards = []
    research_cards = []
    for exhibit in exhibits:
        ar_asset = ar_assets.get(exhibit.key)
        write_exhibit(output, exhibit, address, reviews, ar_asset=ar_asset)
        filename = exhibit.key + '.html'
        ar_action = f'<p>{link(filename + "#ar", "View in AR")}</p>' if ar_asset else ''
        group = cards if exhibit.model else research_cards
        group.append(f'<article>{image(exhibit.poster, exhibit.title)}'
                     f'<h2>{link(filename, exhibit.title, "card-title")}</h2>'
                     f'<p>{escape(exhibit.summary)}</p>{ar_action}</article>')
    write_entry_pages(output, cards, research_cards, quick_look, baseline.inputs[0][0], document, image, link,
                      has_upload=with_upload, segmentation_enabled=segmentation_enabled)
    write_development_evidence(output, quick_look, document, link, has_upload=with_upload)
    write_comparison(output, [by_key[key] for key in catalog['comparison']], has_upload=with_upload)
    write_food_benchmark(output, run_root, address, document)
    write_registry(output, exhibits, reviews, pilot_file)
    write_deck(output, exhibits, reviews)
    write_phone_checklist(output, exhibits)
    write_research(output, exhibits, reviews, document, image, link)
    (output / 'triposr-e2.html').write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta http-equiv="refresh" content="0; url=triposr-preprocessed.html">'
        '<title>Burger after image preprocessing</title>'
        '<a href="triposr-preprocessed.html">Open the processed image result</a></html>',
        encoding='utf-8',
    )
    write_release(output, exhibits, commit, address, archive)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-root', type=Path, required=True, help='MenuAR .local development artifact directory')
    parser.add_argument('--output', type=Path, required=True, help='A new directory for the static gallery')
    parser.add_argument('--base-url', required=True, help='The actual gallery URL encoded in result QR images')
    parser.add_argument('--reviews', type=Path, help='Optional local JSON records of independent reviews')
    parser.add_argument('--archive', type=Path, help='Optional new ZIP path for the generated presentation')
    parser.add_argument('--quick-look', action='store_true', help='Export the burger USDZ and include iPhone AR navigation.')
    parser.add_argument('--with-upload', action='store_true', help='Link to the local app upload route.')
    parser.add_argument('--extra-exhibit', type=Path, help='An approved public run to add to Results.')
    args = parser.parse_args()
    build(args.run_root, args.output, args.base_url, load_reviews(args.reviews), args.archive,
          args.quick_look, with_upload=args.with_upload, extra_exhibit=args.extra_exhibit)
    print(args.output.resolve())


if __name__ == '__main__':
    main()
