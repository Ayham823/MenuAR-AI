"""Render a matched-view review sheet for explicitly released CC0 development outputs."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageOps
import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools/project_control'))
from render_evidence import mesh_view


def make_sheet(index, root, output, objects):
    groups = defaultdict(dict)
    for row in json.loads(index.read_text())['runs']:
        if row['license'] == 'CC0-1.0' and row['status'] == 'succeeded':
            groups[row['object_id']][row['level']] = row
    canvas = Image.new('RGB', (1025, 48+len(objects)*144), 'white')
    draw = ImageDraw.Draw(canvas)
    for i, label in enumerate(('Original (resized)', 'U2-Net mask', 'L1 / base', 'L2 / preprocessing', 'L3 / segmentation')):
        draw.text((12+i*202, 10), label, fill='black')
    for j, key in enumerate(objects):
        group = groups[key]
        source = next(iter(group.values()), None)
        if not source:
            raise ValueError('No released successes for ' + key)
        def asset(row, name):
            path = root/row['cohort']/'store'/row['run_id']/name
            if sha256(path.read_bytes()).hexdigest() != row['files'][name]:
                raise ValueError('Release file has changed')
            return path
        images = []
        with Image.open(asset(source,source['original'])) as original:
            images.append(ImageOps.exif_transpose(original).convert('RGB'))
        segment = group.get('segmentation')
        if segment:
            with Image.open(asset(segment, 'mask.png')) as mask:
                images.append(mask.convert('RGB'))
        else:
            images.append(None)
        for level in ('triposr','preprocessing','segmentation'):
            row = group.get(level)
            images.append(mesh_view(trimesh.load_mesh(asset(row,'model.glb'), process=False),
                                    (0,2,1)) if row else None)
        y = 35+j*144
        for i,picture in enumerate(images):
            if picture:
                picture.thumbnail((190,117))
                canvas.paste(picture,(12+i*202+(190-picture.width)//2,y))
            else:
                draw.text((12+i*202,y+40),'No output',fill='black')
        draw.text((12,y+120),key,fill='black')
    canvas.save(output)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('index',type=Path)
    p.add_argument('root',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('objects',nargs='+')
    args=p.parse_args()
    make_sheet(args.index,args.root,args.output,args.objects)
