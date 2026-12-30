"""Offline NBV-03 demonstration. All displayed scores are computed by Python.

Run from the lab with .venv/Scripts/python.exe experiments/nbv03_viewer.py
Use --no-browser for batch evaluation. Only reference simulation data is written.
"""
import hashlib
import json
import platform
import subprocess
import sys
import webbrowser
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import plotly
import rtree
import trimesh
from plotly.offline import get_plotlyjs

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from fa_monbv.evaluation import visibility as vis
from fa_monbv.geometry import views
from fa_monbv.mathematics import coverage as cov
from fa_monbv.simulation import reference_scene as ref


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def git_head():
    try:
        return subprocess.check_output(
            ['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def main():
    scene = ref.build_reference(ROOT / 'workspace' / 'assets' / ref.ASSET)
    poses = vis.protocol()
    pairs = []
    for i, p in enumerate(poses, start=1):
        pairs.append(vis.trace(scene, *p))
        if i % 8 == 0 or i == len(poses):
            print(f'Ray casting: {i}/{len(poses)}', flush=True)
    frames, masks = map(np.stack, zip(*pairs))
    weights = vis.sample_weights(scene.mesh, scene.face_ids)
    target = vis.fixed_target(masks)
    groups = {'all': target}
    for k, (start, stop) in scene.parts.items():
        groups[k] = target & (scene.face_ids >= start) & (scene.face_ids < stop)

    # Table lookups in the browser. Python owns the reference masks and scores.
    stats, codes = [], []
    for a in masks:
        stats.append([])
        codes.append([])
        for b in masks:
            state = np.select([a & b, a, b], [2, 1, 3], default=0).astype('u1')
            codes[-1].append((state[target] + 48).tobytes().decode('ascii'))
            row = {}
            for name, g in groups.items():
                n = np.bincount(state[g], minlength=4).tolist()
                scores = vis.measure(a, b, g, weights) if g.any() else (None,)*3
                display = None if scores[0] is None else [
                    f'{scores[0]:.2%}', f'+{100*scores[1]:.2f}', f'{scores[2]:.2%}']
                row[name] = dict(counts=n, scores=scores, display=display)
            stats[-1].append(row)
    initial = stats[8][10]
    run = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
    out = ROOT / 'results' / 'nbv03' / run
    out.mkdir(parents=True, exist_ok=False)
    files = [vis.__file__, views.__file__, cov.__file__, ref.__file__, __file__]
    summary = dict(
        stage='NBV-03', source='simulation', metric='reachable_area_fraction_v1',
        run=run, family=ref.FAMILY, asset_sha256=ref.SHA256, seed=ref.SEED,
        samples=len(weights), reachable=int(target.sum()), mass=float(weights[target].sum()),
        units='relative', radius=1.0, hfov_deg=70.0, size=[640,480], eps=1e-6,
        camera_error=0, accepted=True, geometry='opaque two-sided first hit',
        sampling='by area; inverse exact triangle multiplicity', index_base=0,
        target='union over frozen poses', views_deg=poses.tolist(), A=8, B=10,
        frame_counts=frames.sum(1).tolist(), visible_counts=masks.sum(1).tolist(),
        blocked_counts=(frames & ~masks).sum(1).tolist(),
        counts_order=['remaining','only_A','overlap','new_in_B'],
        scores_order=['before','reference_gain','after'], default_pair=initial,
        git_head=git_head(), sha256={Path(f).name:sha(f) for f in files},
        versions=dict(python=platform.python_version(), numpy=np.__version__,
                      trimesh=trimesh.__version__, rtree=rtree.__version__, plotly=plotly.__version__))
    np.savez_compressed(out / 'reference.npz', poses=poses, points=scene.points,
                        face_ids=scene.face_ids, frames=frames, masks=masks,
                        target=target, weights=weights)
    summary['reference_sha256'] = sha(out / 'reference.npz')
    dump = lambda obj: json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(',',':'))
    (out / 'scene.json').write_text(json.dumps(summary, indent=2, allow_nan=False), encoding='utf-8')
    mesh = scene.mesh
    model = dict(type='mesh3d', **dict(zip('xyz', mesh.vertices.T.tolist())),
                 **dict(zip('ijk',mesh.faces.T.tolist())),
                 vertexcolor=['#%02x%02x%02x' % tuple(v[:3]) for v in mesh.visual.vertex_colors],
                 flatshading=True, hoverinfo='skip', lighting=dict(ambient=.82,diffuse=.55,specular=.05))
    data = dict(meta=summary, model=model, points=scene.points[target].round(6).tolist(),
                groups={k:np.flatnonzero(g[target]).tolist() for k,g in groups.items()},
                cameras=[views.pose(*p)[0].tolist() for p in poses],
                stats=stats, codes=codes)
    path = out / 'scene.html'
    path.write_text(PAGE.replace('%%DATA%%',dump(data)).replace('%%PLOT%%',get_plotlyjs()),encoding='utf-8')
    print('NBV-03 | simulation | A=(0,30) B=(90,30)')
    print(f"Reachable: {summary['reachable']}/{len(weights)} | weighted total: {summary['mass']}")
    for k,i in [('A',8),('B',10)]:
        print(f'{k}: frame={frames[i].sum()} visible={masks[i].sum()} blocked={summary["blocked_counts"][i]}')
    for k,v in initial.items():
        x,g,y = v['scores']
        if x is not None:
            print(f"{k}: {x:.2%} + {100*g:.2f} pp -> {y:.2%} | new={v['counts'][3]}")
    print(path)
    if '--no-browser' not in sys.argv:
        webbrowser.open(path.as_uri())


PAGE = r'''<!doctype html><html lang="en" dir="ltr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>FA-MONBV · NBV-03 — Visibility and occlusion</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#f0f4f3;color:#173735;font:15px/1.55 Tahoma,Arial,sans-serif}
main{max-width:1410px;margin:auto;padding:18px 3vw 28px}
header,nav,.row,.toolbar,footer,.legend{display:flex;align-items:center;justify-content:space-between;gap:9px;flex-wrap:wrap}
h1,h2,p{margin:0}h1{font-size:26px}h2{font-size:16px}small,p,footer{font-size:13px;color:#4f6866}
bdi,.num{font:600 14px/1.5 Consolas,monospace;direction:ltr;unicode-bidi:isolate}
.brand{font-size:18px;color:#105850;letter-spacing:.7px}.pill{background:#dbefe6;color:#075b4a;border-radius:6px;padding:4px 9px;font-size:13px}
button,select{font:inherit;color:#1b403e;background:white;border:1px solid #c7d9d6;padding:6px 11px;border-radius:8px;cursor:pointer}
button:hover,button.active{background:#096357;color:white;border-color:#096357}
button:focus-visible,select:focus-visible{outline:3px solid #00ac9b}
.card,.meter{border-radius:15px;background:white;border:1px solid #d7e3e1;min-width:0}
.panel{padding:16px;display:grid;gap:12px;align-content:start}
hr{border:0;border-top:1px solid #dbe5e4;width:100%;margin:0}
.layout{display:grid;grid-template-columns:333px minmax(0,1fr);gap:14px;margin:14px 0}
.metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:15px 0 0}
.meter{padding:12px 18px}.meter span{display:block;font-size:14px}.meter bdi{display:block;font-size:26px}
.meter.pick{background:#075f54;color:white}.meter.pick small{color:#d1f6e6}
#plot{height:418px;background:#132e34;direction:ltr}
.toolbar,.legend{padding:11px 14px}
.legend{font-size:13px;justify-content:space-around}
.legend>span{display:flex;align-items:center;gap:6px}
.dot{width:10px;height:10px;display:inline-block;border-radius:50%}
label{font-size:14px}select{width:100%;font-size:14px;margin-top:4px}
input{accent-color:#096357}
.camA{color:#1661ac}.camB{color:#af4d12}
nav button{font-size:13px;flex:auto}
#prior,#new{font-size:17px}
.hint{padding:10px 11px;background:#eef6f3;border-radius:9px;color:#2a5651;font-size:13px}
.track{height:9px;background:#e7efef;border-radius:6px;display:flex;overflow:hidden;direction:ltr}.track>i{display:block}
#parts{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}
.part{padding:11px 13px;display:grid;gap:7px;text-align:left}
.part:hover,.part.active{background:#f0faf6;color:#143f3c;border-color:#067f69}
.part .num{font-size:13px}.part small{font-size:12px}
#summary{font-size:13px}.plotcard{overflow:hidden;align-self:start}
.table{padding:14px 17px;display:grid;gap:11px}footer{margin-top:13px}
@media(max-width:890px){.layout{grid-template-columns:1fr}.metrics,#parts{grid-template-columns:1fr 1fr}.meter bdi{font-size:21px}.meter{padding:10px}.panel{grid-template-columns:1fr 1fr}.wide,hr,nav{grid-column:1/-1}h1{font-size:21px}#plot{height:360px}}
@media(max-width:490px){.panel,#parts{grid-template-columns:1fr}.legend{display:grid;grid-template-columns:1fr 1fr}button{padding:6px 8px}.meter bdi{font-size:19px}.meter span{font-size:13px}.toolbar{gap:8px}}
</style></head>
<body><main>
<header><div><div class="row" style="justify-content:flex-start"><span class="pill">Saved reference simulation</span><small>Visibility and occlusion</small></div>
<h1>What did camera B add?</h1></div>
<div><bdi class="brand">FA-MONBV / NBV-03</bdi><p id="scope"></p></div></header>
<div class="metrics">
<div class="meter"><span>Coverage from A</span><bdi id="before"></bdi><small>of the observable area</small></div>
<div class="meter pick"><span>Gain from B after A</span><bdi id="gain"></bdi><small>percentage points gained</small></div>
<div class="meter"><span>Coverage after both shots</span><bdi id="after"></bdi><small>Each point counts once</small></div>
<div class="meter"><span>New samples in B</span><bdi id="nnew"></bdi><small>Unweighted count</small></div>
</div>
<div class="layout">
<aside class="card panel">
<div class="wide row"><h2>Camera poses</h2><small>Azimuth then elevation</small></div>
<label class="camA">A · First shot<select dir="ltr" id="a"></select></label>
<label class="camB">B · Second shot<select dir="ltr" id="b"></select></label>
<nav><button id="same">Repeat A</button><button id="swap">Swap A and B</button><button id="reset">Reset</button></nav>
<hr>
<div class="wide"><h2>From framing to visibility</h2><small>Whole dish out of 4096 samples</small></div>
<div><div class="row"><b class="camA">A</b><bdi id="prior"></bdi></div><p id="detailA"></p></div>
<div><div class="row"><b class="camB">B</b><bdi id="new"></bdi></div><p id="detailB"></p></div>
<div class="hint wide" id="hint"></div>
</aside>
<section class="card plotcard">
<div class="toolbar"><nav><button id="points">Samples</button><button id="mesh">Model</button><button id="only">New only</button></nav>
<label><input type="checkbox" id="camera" checked> Cameras</label><button id="home">Initial view</button></div>
<div id="plot"></div><div class="legend" id="legend"></div>
</section></div>
<section class="card table">
<div class="row"><h2>Component coverage</h2><button id="all">Whole dish</button></div>
<div id="parts"></div>
<p>Select a component to isolate its samples. Blue shows previous coverage and green shows new coverage. Each component has its own denominator. Dish coverage uses weights corrected for duplicate triangles.</p>
</section>
<footer><div>Results computed in Python for each pair among 33 fixed poses. For evaluation only. Drag to rotate and scroll to zoom.</div><bdi>Kenney Food Kit · CC0 / 640 × 480 · 70°</bdi></footer>
</main><script>%%PLOT%%</script><script>
const D=%%DATA%%, M=D.meta, $=id=>document.getElementById(id);
const names={all:'Whole dish','bun-top':'Top bun',cheese:'Cheese',patty:'Meat','bun-bottom':'Bottom bun'};
const colors=['#72919b','#559aff','#c2a2fc','#18ddb2'],labels=['remaining','A only','shared','New in B'];
const fmt=t=>t===null?'—':(100*t).toFixed(2)+'%';
const eye=()=>({eye:$('camera').checked ? {x:.75,y:.80,z:.52} : {x:1.15,y:1.25,z:.8},up:{x:0,y:0,z:1}});
let part='all', mode='points', drawn=false;
for(const id of ['a','b']){
 $(id).innerHTML=M.views_deg.map(([az,el],i)=>'<option value="'+i+'">#'+(i+1)+'  ·  '+az+'°  /  '+el+'°</option>').join('');
 $(id).onchange=render;
}
function marker(i,id,clr){
 const [x,y,z]=D.cameras[i];
 return {type:'scatter3d',mode:'lines+markers+text',x:[0,x],y:[0,y],z:[0,z],
 text:['',id],textposition:'top center',textfont:{color:clr,size:17},
 marker:{color:clr,size:[0,7]},line:{width:4,dash:'dash',color:clr},hoverinfo:'skip'};
}
function render(){
 const a=+$('a').value,b=+$('b').value,stats=D.stats[a][b],row=stats[part],code=D.codes[a][b];
 const [before,gain,after]=row.scores;
 $('scope').textContent=names[part]+'  ·  '+D.groups[part].length+' observable samples';
 const formatted=row.display||['—','—','—'];$('before').textContent=formatted[0];$('gain').textContent=formatted[1];
 $('after').textContent=formatted[2];$('nnew').textContent=row.counts[3];
 $('hint').textContent=a===b?'Repeating the same pose adds no new samples.':'The denominator stays fixed when you change cameras. Swap the shots to compare gains. Combined coverage stays the same.';
 for(const [i,k] of [[a,'A'],[b,'B']]){
   $(k==='A'?'prior':'new').textContent=M.visible_counts[i]+' / '+M.frame_counts[i];
   $('detail'+k).textContent='visible in frame · '+M.blocked_counts[i]+' occluded';
 }
 for(const k of ['points','mesh','only','all'])$(k).classList.toggle('active',k==='all'?part==='all':mode===k);
 $('parts').innerHTML='';
 for(const name of Object.keys(names).slice(1)){
   const r=stats[name],[v,g,t]=r.scores;
   const el=document.createElement('button'); el.className='part'+(part===name?' active':'');
   el.innerHTML='<div class="row"><strong>'+names[name]+'</strong><bdi>'+(r.display?r.display[2]:'—')+'</bdi></div>'+
   '<div class="track"><i style="background:#4785e1;width:'+fmt(v)+'"></i><i style="background:#049e79;width:'+fmt(g)+'"></i></div>'+
   '<small>'+r.counts[3]+' new out of '+D.groups[name].length+' observable</small>';
   el.onclick=()=>{part=name;mode='points';render()};$('parts').append(el);
 }
 const base=[];
 if(mode==='mesh')base.push(D.model);
 $('legend').innerHTML='';
 for(const k of [1,2,3,0]){
   const indexes=D.groups[part].filter(i=>Number(code[i])===k);
   $('legend').innerHTML+='<span><i class="dot" style="background:'+colors[k]+'"></i>'+labels[k]+'<bdi>'+row.counts[k]+'</bdi></span>';
   if(mode==='mesh'||(mode==='only'&&k!==3))continue;
   const dim=j=>indexes.map(i=>D.points[i][j]);
   base.push({type:'scatter3d',mode:'markers',x:dim(0),y:dim(1),z:dim(2),marker:{color:colors[k],opacity:k===0 ? .36 : 1,size:k===3?4.5:3.5},
    hovertemplate:labels[k]+'<extra></extra>'});
 }
 if($('camera').checked){
   base.push(marker(a,a===b?'A = B':'A','#79b3ff'));
   if(a!==b)base.push(marker(b,'B','#ff9a4b'));
 }
 if(!base.length||mode==='only'&&row.counts[3]===0){
   base.push({type:'scatter3d',mode:'markers',x:[0],y:[0],z:[0],marker:{opacity:0},hoverinfo:'skip'});
 }
 const lim=$('camera').checked?1.15:.66, ax={range:[-lim,lim],visible:false,autorange:false};
 const bg='#132e34', layout={showlegend:false,paper_bgcolor:bg,margin:{l:0,r:0,b:0,t:0},uirevision:'view'+lim,
 scene:{bgcolor:bg,xaxis:ax,yaxis:{...ax},zaxis:{...ax,range:[-.5,lim]},camera:eye(),aspectmode:'data',dragmode:'turntable'},
 annotations:mode==='only'&&row.counts[3]===0?[{text:'No new samples',font:{color:'white',size:17},showarrow:false,x:.5,y:.2,xref:'paper',yref:'paper'}]:[]};
 const opts={displayModeBar:false,scrollZoom:true,responsive:true};
 if(drawn) Plotly.react('plot',base,layout,opts);
 else{Plotly.newPlot('plot',base,layout,opts);drawn=true}
}
function reset(){$('a').value=M.A;$('b').value=M.B;part='all';mode='points';$('camera').checked=true;render()}
$('reset').onclick=reset;
$('swap').onclick=()=>{const a=$('a').value;$('a').value=$('b').value;$('b').value=a;render()};
$('same').onclick=()=>{$('b').value=$('a').value;render()};
$('all').onclick=()=>{part='all';mode='points';render()};
$('camera').onchange=render;
$('home').onclick=()=>Plotly.relayout('plot',{'scene.camera':eye()});
for(const k of ['points','mesh','only'])$(k).onclick=()=>{mode=k;if(k==='mesh')part='all';render()};
reset();
</script></body></html>'''

if __name__ == '__main__':
    main()
