"""Generate the NBV-01 offline reference viewer, run record, and sample arrays."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import platform

import numpy as np
import plotly
from plotly.offline import get_plotlyjs
import trimesh

from fa_monbv.simulation import reference_scene as ref

ROOT = Path(__file__).resolve().parents[1]
ASSET = ROOT / "workspace" / "assets" / ref.ASSET
PARTS = ("bun-top", "cheese", "patty", "bun-bottom")
CAM_COLORS = ("#12669a", "#b44d19")


def coords(values, keys="xyz"):
    return dict(zip(keys, np.asarray(values).T.tolist()))


def segments(starts, ends, color, width):
    rows = []
    for a, b in zip(starts, ends, strict=True):
        rows.extend([list(a), list(b), [None] * 3])
    return dict(type="scatter3d", mode="lines", hoverinfo="skip",
                line=dict(color=color, width=width), **coords(rows))


def traces(s, cameras):
    mesh = s.mesh
    colors = ["#%02x%02x%02x" % tuple(c[:3]) for c in mesh.visual.vertex_colors]
    layers = []
    for name in PARTS:
        i, j = s.parts[name]
        faces = mesh.faces[i:j]
        layers.append(dict(type="mesh3d", **coords(mesh.vertices),
                           **coords(faces, "ijk"), vertexcolor=colors,
                           flatshading=True, lighting=dict(ambient=.81, diffuse=.54,
                           specular=.05), hoverinfo="skip"))

    layers.append(dict(type="scatter3d", mode="markers", visible=False,
                       **coords(s.points), hoverinfo="skip",
                       marker=dict(size=2.1, color="#007f78", opacity=.84)))
    p = s.points[::22]
    normals = mesh.face_normals[s.face_ids[::22]]
    layers.append(dict(**segments(p, p + .095 * normals, "#007c79", 4), visible=False))

    # Ground grid at the bottom of the model, in relative units.
    z = float(mesh.bounds[0, 2])
    starts, ends = [], []
    for x in np.linspace(-.8, .8, 17):
        starts.extend([[x, -.8, z], [-.8, x, z]])
        ends.extend([[x, .8, z], [.8, x, z]])
    layers.append(segments(starts, ends, "#d1dbd9", 1.7))
    for camera, color in zip(cameras, CAM_COLORS, strict=True):
        c = np.array(camera.position)
        d = np.array(camera.forward)
        # A short pyramid glyph marks the optical axis, not a calibrated FOV.
        right = np.cross(d, [0., 0., 1.])
        right /= np.linalg.norm(right)
        up = np.cross(right, d)
        corners = [c + .15*d + a*.087*right + b*.061*up
                   for a, b in [(1, 1), (1, -1), (-1, -1), (-1, 1)]]
        layers.append(segments([c]*4+corners, corners+corners[1:]+corners[:1], color, 5))
        ray = segments([c], [c+d], color, 3)
        ray["line"]["dash"] = "dash"
        layers.append(ray)
        layers.append(dict(type="scatter3d", mode="markers+text", **coords([c]),
                           text=["  "+camera.name+"  "], textposition="top center",
                           textfont=dict(size=19, color=color), hoverinfo="skip",
                           marker=dict(size=5, color=color)))
    return layers


def make_viewer(s, cameras):
    # All geometry comes from the Python simulation. JS changes presentation only.
    page = """<!doctype html><html lang="en" dir="ltr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FA-MONBV | NBV-01</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#eef3f2;color:#183937;font:16px/1.6 Tahoma,Arial,sans-serif}
header,main,footer{max-width:1330px;margin:auto;padding:18px 3vw}header{display:flex;align-items:center;justify-content:space-between}
main{display:grid;grid-template-columns:298px minmax(0,1fr);gap:16px;padding-block:0}
aside,article{background:white;border:1px solid #d6e0de;border-radius:17px;overflow:hidden}
aside{padding:23px}article{position:relative;display:flex;flex-direction:column;background:#fdfefd}
bdi,.num{direction:ltr;unicode-bidi:isolate;font:600 14px Consolas,monospace}
header bdi{font-size:18px;letter-spacing:.6px}h1{font-size:26px;margin:4px 0}p{font-size:14px;color:#456461;margin:5px 0 14px}
small{font-weight:bold;color:#006958}h2{font-size:15px;margin:0 0 7px}hr{border:none;border-top:1px solid #e2eae8;margin:15px 0}
label{display:flex;align-items:center;gap:9px;padding:4px 0;cursor:pointer}input{accent-color:#006857;width:17px;height:17px}i{border-radius:50%;height:11px;width:11px;display:inline-block;margin-left:5px}
button{font:inherit;font-size:14px;padding:7px 14px;border-radius:9px;border:1px solid #cedddb;background:#fff;color:inherit;cursor:pointer}
button[aria-pressed=true],button:hover{background:#095e53;color:white;border-color:#095e53}
.tools{display:flex;gap:6px;position:absolute;z-index:3;right:14px;left:14px;top:14px;flex-wrap:wrap}
#reset{margin-inline-start:auto}#plot{height:100%;width:100%;position:absolute;inset:0;direction:ltr}
#stage{position:relative;min-height:530px;flex:1}
.legend{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;padding:11px 18px;font-size:13px;border-top:1px solid #dfebe7;color:#335351}
.metric{display:flex;align-items:center;justify-content:space-between;gap:5px;padding-block:4px}
.metric bdi{color:#0a655d}footer{font-size:13px;color:#54706e;display:flex;flex-wrap:wrap;gap:12px;justify-content:space-between}
#msg{font-size:14px;background:#f1f7f4;padding:10px;margin-top:12px;border-radius:7px;min-height:62px}
@media(max-width:800px){main{display:flex;flex-direction:column}article{order:-1}#stage{min-height:440px}.tools{top:8px;right:6px;left:6px}button{font-size:12px;padding:7px 9px}header bdi{font-size:14px}aside{padding:15px}}
</style><header><bdi>FA-MONBV / NBV-01</bdi><small>Reference simulation · offline</small></header>
<main><aside><small>Prebuilt reference model</small><h1>Cheeseburger</h1>
<p>Drag to rotate and scroll to zoom. The pyramids show the positions and orientations of the two cameras.</p>
<div class="metric">Mesh vertices<bdi>__NV__</bdi></div><div class="metric">Mesh triangles<bdi>__NF__</bdi></div>
<div class="metric">Surface samples<bdi>__NP__</bdi></div>
<hr><h2>Reference model parts</h2>
<label><input checked type="checkbox" class="part">Top bun</label>
<label><input checked type="checkbox" class="part">Cheese</label>
<label><input checked type="checkbox" class="part">Meat</label>
<label><input checked type="checkbox" class="part">Bottom bun</label>
<hr><h2>Test poses</h2>
<div class="metric"><span><i style="background:#12669a"></i>Camera A</span><bdi>__A__</bdi></div>
<div class="metric"><span><i style="background:#b44d19"></i>Camera B</span><bdi>__B__</bdi></div>
<p>Relative coordinates in X, Y, Z. The origin is at the center of the bounding box. The Z axis points up.</p>
<div id="msg" aria-live="polite">Loading scene…</div></aside>
<article><div id="stage"><div class="tools">
<button class="mode">Model</button><button class="mode">Samples</button><button class="mode">Normals</button><button id="reset">Reset</button>
</div><div id="plot"></div></div><div class="legend"><label><input type="checkbox" id="cams" checked> Show both cameras</label><span>Changing the view does not affect the test poses</span></div></article>
</main><footer><span>Geometry only · This stage does not estimate coverage or recommend viewpoints.</span><bdi>Kenney · Food Kit · CC0 · seed __SEED__</bdi></footer>
<script>__JS__</script><script>
const plot=document.getElementById('plot'),data=__DATA__;
const view=()=>({eye:{x:1.03,y:1.12,z:.54},center:{x:0,y:0,z:0},up:{x:0,y:0,z:1}});
const axis=range=>({range,visible:false,autorange:false});
const layout={paper_bgcolor:'#fdfefd',margin:{t:42,b:0,l:0,r:0},showlegend:false,
scene:{xaxis:axis([-.95,1.04]),yaxis:axis([-.95,1.04]),zaxis:axis([-.46,.8]),
aspectmode:'data',camera:view(),dragmode:'turntable',uirevision:'nbv01'}};
const modes=Array.from(document.querySelectorAll('.mode')),parts=Array.from(document.querySelectorAll('.part'));
const cams=document.getElementById('cams'),msg=document.getElementById('msg');
let mode=0;
function show(k){
 mode=k;
 modes.forEach((b,j)=>b.setAttribute('aria-pressed',String(j===mode)));
 parts.forEach(b=>{b.disabled=mode!==0;b.indeterminate=mode!==0});
 const visible=[...parts.map(b=>mode===0&&b.checked),mode===1,mode===2,true,...Array(6).fill(cams.checked)];
 if(mode===2)visible.fill(true,0,4);
 msg.textContent=['Hiding a layer affects only the display. Component names are used only in the simulation.',
 'Samples include internal and occluded surfaces. These do not represent coverage.',
 'Lines show selected triangle normals based on vertex order.'][k];
 return Plotly.restyle(plot,{visible});
}
Plotly.newPlot(plot,data,layout,{responsive:true,displayModeBar:false,scrollZoom:true,displaylogo:false}).then(()=>{
 modes.forEach((b,k)=>b.onclick=()=>show(k));
 [...parts,cams].forEach(b=>b.onchange=()=>show(mode));
 document.getElementById('reset').onclick=async()=>{[...parts,cams].forEach(b=>b.checked=true);await show(0);Plotly.relayout(plot,{'scene.camera':view()})};
 show(0);
}).catch(()=>msg.textContent='Unable to display the scene. Open this file in a browser that supports WebGL.');
</script></html>"""
    values = dict(NV=len(s.mesh.vertices), NF=len(s.mesh.faces), NP=len(s.points),
                  SEED=ref.SEED, DATA=json.dumps(traces(s, cameras), allow_nan=False),
                  JS=get_plotlyjs())
    for cam in cameras:
        values[cam.name] = "(%s)" % ", ".join(f"{a:.3f}" for a in cam.position)
    for key, value in values.items():
        page = page.replace("__"+key+"__", str(value))
    return page


def main():
    s = ref.build_reference(ASSET)
    cameras = ref.camera_pair()
    run = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    out = ROOT / "results" / "nbv01" / run
    out.mkdir(parents=True, exist_ok=False)
    np.savez_compressed(out / "reference.npz", points=s.points, face_ids=s.face_ids,
                        normals=s.mesh.face_normals[s.face_ids])
    record = dict(stage="NBV-01", run=run, type="synthetic_geometry_only",
                  source=ref.SOURCE, license="Kenney Food Kit CC0-1.0", family=ref.FAMILY,
                  sha256=ref.SHA256, seed=ref.SEED, samples=len(s.points),
                  parts=s.parts, vertices=len(s.mesh.vertices), triangles=len(s.mesh.faces),
                  frame="food_z_up_ccw", rotation=ref.Y_TO_Z.tolist(),
                  center=s.center.tolist(), scale=s.scale, units="relative",
                  cameras=[vars(c) for c in cameras], python=platform.python_version(),
                  numpy=np.__version__, trimesh=trimesh.__version__, plotly=plotly.__version__,
                  code={p.name: sha256(p.read_bytes()).hexdigest()
                        for p in [Path(ref.__file__), Path(__file__)]})
    (out / "scene.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    (out / "scene.html").write_text(make_viewer(s, cameras), encoding="utf-8")
    print(f"NBV-01 | {len(s.parts)} parts | {len(s.mesh.vertices)} vertices | "
          f"{len(s.mesh.faces)} faces | {len(s.points)} samples | {len(cameras)} poses")
    print(out / "scene.html")


if __name__ == "__main__":
    main()
