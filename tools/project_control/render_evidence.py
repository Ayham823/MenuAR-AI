"""Create diagnostic visuals from the recorded, local MenuAR development runs."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean

import numpy as np
from PIL import Image, ImageDraw, ImageFont
import trimesh

FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'


def heading(draw, title, subtitle):
    draw.text((32, 20), title, fill='#153f37', font=ImageFont.truetype(FONT, 31))
    draw.text((32, 65), subtitle, fill='#435a55', font=ImageFont.truetype(FONT, 17))


def mesh_view(mesh, axes):
    canvas = Image.new('RGB', (215, 215), '#e4eeea')
    draw = ImageDraw.Draw(canvas)
    vertices = mesh.vertices - mesh.bounds.mean(axis=0)
    xy = vertices[:, axes[:2]] * (180 / mesh.extents.max())
    xy[:, 1] *= -1
    xy += 107.5
    face_colors = mesh.visual.vertex_colors[mesh.faces, :3].mean(axis=1).astype(int)
    depth = vertices[mesh.faces, axes[2]].mean(axis=1)
    for index in np.argsort(depth):
        draw.polygon([tuple(p) for p in xy[mesh.faces[index]]], fill=tuple(face_colors[index]))
    return canvas


def contact_sheet(source, processed, model, path):
    mesh = trimesh.load_mesh(model, process=False)
    canvas = Image.new('RGB', (1216, 370), '#f8f9f4')
    draw = ImageDraw.Draw(canvas)
    heading(draw, 'TripoSR on CPU', 'Upstream fixture and orthographic views of the recorded, vertex-colored GLB.')
    panels = [('Original fixture', source), ('E2 preprocessed input', processed)]
    panels.extend((label, mesh_view(mesh, axes)) for label, axes in [
        ('Front (+Z)', (0, 1, 2)), ('Side (+X)', (2, 1, 0)), ('Top (+Y)', (0, 2, 1))])
    for number, (label, item) in enumerate(panels):
        x = 32 + number * 235
        if isinstance(item, Path):
            with Image.open(item) as source_image:
                picture = source_image.convert('RGBA')
            picture.thumbnail((215, 215))
            tile = Image.new('RGB', (215, 215), '#d0d6d3')
            tile.paste(picture, ((215-picture.width)//2, (215-picture.height)//2), picture)
        else:
            tile = item
        canvas.paste(tile, (x, 100))
        draw.text((x, 326), label, fill='#163b36', font=ImageFont.truetype(FONT, 17))
    canvas.save(path)


def chart(report, path, *, labels=('E0', 'E1', 'E1-F', 'E3')):
    canvas = Image.new('RGB', (780, 353), '#f8f9f4')
    draw = ImageDraw.Draw(canvas)
    heading(draw, 'FAAR development pilot', 'Synthetic sphere validation point MSE · lower is better')
    baseline = report['E0-development']['point_mean']
    rows = [(labels[0], baseline)]
    for arm, label in zip(('E1', 'E1-F', 'E3'), labels[1:], strict=True):
        values = [row['validation']['point_mean'] for row in report['arms']
                  if row['arm'] == f'{arm}-development']
        rows.append((label, mean(values)))
    font = ImageFont.truetype(FONT, 16)
    bar_start = 50 + round(max(draw.textlength(label, font=font) for label, _ in rows))
    scale = (616 - bar_start) / max(value for _, value in rows)
    for index, (label, value) in enumerate(rows):
        y = 106 + 48 * index
        draw.text((32, y), label, fill='#163b36', font=font)
        draw.rectangle((bar_start, y, bar_start + value * scale, y + 25), fill='#267f72')
        draw.text((635, y + 2), f'{value:.5f}', fill='#163b36', font=font)
    draw.text((32, 310), f'{labels[0]} is a single reference. Trained arms show means across three seeds.', fill='#435a55', font=font)
    canvas.save(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('original', 'processed', 'glb', 'run', 'pilot', 'output'):
        parser.add_argument('--' + name, required=True, type=Path)
    args = parser.parse_args()
    run = json.loads(args.run.read_text())
    if sha256(args.glb.read_bytes()).hexdigest() != run['mesh_sha256']:
        raise ValueError('GLB hash does not match the recorded run')
    args.output.mkdir(parents=True, exist_ok=True)
    contact_sheet(args.original, args.processed, args.glb, args.output / 'triposr-cpu-views.png')
    chart(json.loads(args.pilot.read_text()), args.output / 'faar-pilot-mse.png')


if __name__ == '__main__':
    main()
