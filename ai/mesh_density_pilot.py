"""Compare mesh density against a completed CPU TripoSR upload using its exact input."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def run(job, runtime, assets, resolution):
    reference = json.loads((job / 'result.json').read_text())
    source = job / ('preprocessed.png' if reference['generation_level'] in ('segmentation', 'preprocessing') else 'input.png')
    target = job / 'mesh-density'
    if target.exists():
        raise FileExistsError(target)
    if reference.get('provider') != 'triposr' or reference.get('resolution') != 48:
        raise ValueError('Expected a completed resolution-48 TripoSR job')
    if digest(source) != reference['input_sha256'] or digest(job / 'model.glb') != reference['mesh_sha256']:
        raise ValueError('The saved model or input differs from the job record')
    with TemporaryDirectory(dir=job) as temp:
        stage = Path(temp) / f'density-{resolution}'
        subprocess.run([sys.executable, '-E', '-m', 'ai.triposr_cpu',
                        '--source', str(assets / 'TripoSR'), '--weights', str(assets / 'weights'),
                        '--dino-config', str(assets / 'weights/dino-config.json'), '--input', str(source),
                        '--output', str(stage), '--threads', str(reference['threads']), '--resolution', str(resolution)],
                       cwd=runtime, check=True, timeout=600)
        dense = json.loads((stage / 'result.json').read_text())
        for field in ('input_sha256', 'weights_sha256', 'config_sha256', 'dino_config_sha256',
                      'threads', 'torch', 'source_commit', 'device'):
            if dense[field] != reference[field]:
                raise ValueError(f'Unmatched comparison field: {field}')
        from PIL import Image, ImageDraw, ImageFont
        import trimesh
        from tools.project_control.render_evidence import FONT, mesh_view
        from tools.project_control.showcase.export_quicklook import export_quicklook

        width = reference.get('quick_look', {}).get('plate_diameter_cm') or 24
        export_quicklook(stage / 'model.glb', stage / 'model.usdz', dense['mesh_sha256'], width_cm=width)
        sheet = Image.new('RGB', (675, 530), 'white')
        draw = ImageDraw.Draw(sheet)
        rows = []
        for row, (folder, record) in enumerate(((job, reference), (stage, dense))):
            model = folder / 'model.glb'
            mesh = trimesh.load_mesh(model, process=False)
            for col, (label, axes) in enumerate((('Front', (0, 1, 2)), ('Side', (2, 1, 0)), ('Top', (0, 2, 1)))):
                x, y = col * 225, row * 265
                sheet.paste(mesh_view(mesh, axes), (x, y + 35))
                draw.text((x + 6, y + 6), f"{record['resolution']} | {label}",
                          font=ImageFont.truetype(FONT, 18), fill='#16352d')
            rows.append({key: record[key] for key in ('resolution', 'vertices', 'faces', 'elapsed_seconds',
                                                      'peak_rss_mib', 'mesh_sha256')} | {'glb_bytes': model.stat().st_size})
        sheet.save(stage / 'views.png')
        report = {'job_id': job.name, 'input_sha256': dense['input_sha256'], 'runs': rows,
                  'display_width_cm': width, 'physical_ar': 'pending'}
        (stage / 'comparison.json').write_text(json.dumps(report, indent=2) + '\n')
        stage.rename(target)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('job', 'runtime', 'assets'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--resolution', type=int, choices=(64, 96), default=64)
    args = parser.parse_args()
    run(args.job.resolve(), args.runtime.resolve(), args.assets.resolve(), args.resolution)
