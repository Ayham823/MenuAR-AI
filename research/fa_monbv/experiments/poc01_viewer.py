"""FA-MONBV PoC-01. Local presentation and reproducibility driver.
No network dependencies. Launch from the research lab. --snapshot saves only.
--rebuild recomputes all rays and checks them against the packaged masks.
"""
import argparse
from datetime import datetime, timezone
import json
import platform
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from hashlib import sha256
import secrets
import sys
import subprocess
from threading import Lock
import webbrowser
from pathlib import Path
import plotly
import PIL
import rtree
from plotly.offline import get_plotlyjs

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from fa_monbv.algorithms import nbv04, poc01
from fa_monbv.evaluation import sessions
from io import BytesIO
import numpy as np
import trimesh as tm
from fa_monbv.simulation import reference_scene as ref
from fa_monbv.evaluation import visibility as v
from fa_monbv.geometry import views
from PIL import Image, ImageDraw

GRID=v.protocol()
RADIUS=1.5
def make_scene(buf):
    root=tm.load_scene(BytesIO(buf),file_type="glb",process=False)
    parts,meshes={},[]
    start=0
    for name in sorted(root.graph.nodes_geometry):
        transform,k=root.graph[name]
        m=root.geometry[k].copy()
        m.apply_transform(transform)
        if m.visual.kind=="texture":
            m.visual=m.visual.to_color()
        meshes.append(m)
        stop=start+len(m.faces)
        parts[name]=(start,stop)
        start=stop
    m=tm.util.concatenate(meshes)
    xyz,c,r=ref.normalize(m.vertices @ ref.Y_TO_Z.T)
    m.vertices=xyz
    if not np.isfinite(m.area_faces).all() or (m.area_faces<=0).any():
        raise ValueError('Invalid faces')
    p,i=tm.sample.sample_surface(m,ref.SAMPLES,seed=ref.SEED)
    return ref.ReferenceScene(m,parts,c,r,p,i)

def outline(scene,i):
    c,r=views.pose(*GRID[i],RADIUS)
    uv,_=views.project(scene.mesh.vertices,c,r)
    if not np.isfinite(uv).all():
        raise ValueError("Camera outside protocol")
    im=Image.new("1",(640,480))
    pen=ImageDraw.Draw(im)
    for triangle in uv[scene.mesh.faces]:
        pen.polygon(triangle.ravel().tolist(),fill=1)
    return np.asarray(im)

def rebuild(scene):
    masks=[]
    for i,p in enumerate(GRID):
        masks.append(v.trace(scene,*p,radius=RADIUS)[1])
        if (i+1)%8==0 or i==32:
            print(f"reference {i+1}/33",flush=True)
    return np.stack(masks)

PACK=ROOT/'workspace'/'assets'/'poc01_foods.npz'
CHECK='d6999c202ed0f8e1b2257376c590c69b5a3937a17486770dd01de2c4b282bac1'
FOODS=('burger','sandwich','cupcake')
METHODS=('mad','support','shape','constant','az_gap','fixed','random','oracle')
DEFAULT={'food':'burger','start':0,'turn':2,'beta':1.0,'target':'cheese'}
PLAN=nbv04.Planner(GRID)
LOCK=Lock()


def now():
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')


def dump(x):
    return json.dumps(x,ensure_ascii=False,allow_nan=False,separators=(',',':'))


def save(path,x):
    with path.open('x',encoding='utf8') as fp:
        fp.write(dump(x))


def read_pack(recheck):
    if sha256(PACK.read_bytes()).hexdigest()!=CHECK:
        raise ValueError('Data pack hash mismatch')
    foods={}
    with np.load(PACK,allow_pickle=False) as z:
        np.testing.assert_array_equal(z['poses'],GRID)
        info=json.loads(z['metadata'].item())
        for food in FOODS:
            buf=z[food+'_source'].tobytes()
            if sha256(buf).hexdigest()!=info['assets'][food]['sha256']:
                raise ValueError('GLB mismatch')
            scene=make_scene(buf)
            masks,w=z[food+'_masks'],z[food+'_weights']
            if masks.shape!=(len(GRID),ref.SAMPLES):
                raise ValueError('Invalid visibility data')
            np.testing.assert_array_equal(w,v.sample_weights(scene.mesh,scene.face_ids))
            if recheck:
                print('Rebuilding',food,flush=True)
                np.testing.assert_array_equal(masks,rebuild(scene))
            foods[food]=dict(scene=scene,m=masks,w=w,omega=v.fixed_target(masks),cache={})
    return info,foods


def render_model(f):
    m=f['scene'].mesh
    return dict(type='mesh3d',**dict(zip('xyz',m.vertices.T.tolist())),
                **dict(zip('ijk',m.faces.T.tolist())),
                vertexcolor=['#%02x%02x%02x'%tuple(c[:3]) for c in m.visual.vertex_colors],
                flatshading=True,hoverinfo='skip',showlegend=False,
                lighting=dict(ambient=.8,diffuse=.5,specular=.02))


def play(f,method,start,seed=42,beta=1.):
    # Observe only the accepted pose requested by sessions.run.
    def observe(i):
        if method=='constant':
            return 1.
        if i not in f['cache']:
            f['cache'][i]=nbv04.ratio(outline(f['scene'],i))
        return f['cache'][i]
    return sessions.run(PLAN,'shape' if method=='constant' else method,
                        start,f['m'],f['w'],observe,budget=12,seed=seed,beta=beta)


def benchmark(foods,out):
    means={}
    for name,f in foods.items():
        table,all_rows={},{}
        for method in METHODS:
            rows=[]
            for start in range(8):
                pair=[8+start,8+(start+2)%8]
                for seed in range(42,62 if method=='random' else 43):
                    r=play(f,method,pair,seed)
                    r['seed']=seed
                    rows.append(r)
            all_rows[method]=rows
            table[method]=dict(n=len(rows),auc=float(np.mean([x['auc'] for x in rows])),
                final=float(np.mean([x['curve'][-1] for x in rows])),
                move=float(np.mean([sum(s['move'] for s in x['steps']) for x in rows])),
                regret=float(np.mean([s['regret'] for x in rows for s in x['steps']])))
        matches=sum(x['path']==y['path'] for x,y in zip(all_rows['shape'],all_rows['constant'],strict=True))
        means[name]=dict(table=table,matches=matches,reachable=int(f['omega'].sum()))
        save(out/(name+'_runs.json'),all_rows)
        print(name,'| AUC:', ' '.join(f"{k}={r['auc']:.3%}" for k,r in table.items()),
              f'| shape=h1 paths {matches}/8',flush=True)
    return means


def validate(cfg):
    if not isinstance(cfg,dict) or set(cfg)!=set(DEFAULT):
        raise ValueError('Invalid config')
    a,d,b=cfg['start'],cfg['turn'],cfg['beta']
    if type(a)!=int or type(d)!=int or a not in range(8) or d not in range(1,8):
        raise ValueError('Invalid pose index')
    if type(b) not in (float,int) or b not in (0,.5,1,2,4):
        raise ValueError('Invalid beta')
    if cfg['food'] not in FOODS or cfg['target'] not in ('cheese','bun-top'):
        raise ValueError('Invalid asset or component')


def state(foods,cfg):
    validate(cfg)
    a=cfg['start']
    pair=[8+a,8+(a+cfg['turn'])%8]
    f=foods[cfg['food']]
    # Pose choice precedes access to reference masks for the manual demonstration.
    j,_=poc01.guided(PLAN,pair,None)
    k,active=poc01.guided(PLAN,pair,cfg['target'])
    total,overlap,score=poc01.explain(PLAN,pair)
    np.testing.assert_allclose(total-overlap,score,atol=1e-12)
    rows={key:play(f,key,pair,beta=cfg['beta'] if key=='shape' else 1.) for key in METHODS}
    seen=f['m'][pair].any(axis=0)
    def measure(i,mask):
        return v.measure(seen,f['m'][i],mask,f['w'])
    vertical=[]
    for i in PLAN.available(pair):
        if PLAN.az[i]==PLAN.az[j] and PLAN.el[i]!=90:
            vertical.append(dict(j=int(i),total=float(total[i]),overlap=float(overlap[i]),
                             score=float(score[i]),gain=measure(i,f['omega'])[1]))
    manual=None
    if cfg['food']=='burger':
        x,y=f['scene'].parts[cfg['target']]
        face=f['scene'].face_ids
        target=f['omega']&(face>=x)&(face<y)
        manual=dict(target=cfg['target'],active=active,rows=[
            dict(j=i,component=measure(i,target),whole=measure(i,f['omega'])) for i in [j,k]])
    return dict(cfg=cfg,pair=pair,runs=rows,vertical=vertical,manual=manual)


def slim(x):
    return dict(x,runs={k:dict(r,steps=[{key:val for key,val in z.items() if key
        not in ('raw','reference','left')} for z in r['steps']]) for k,r in x['runs'].items()})


def main():
    ap=argparse.ArgumentParser()
    for opt in ('snapshot','no-browser','rebuild'):
        ap.add_argument('--'+opt,action='store_true')
    args=ap.parse_args()
    info,foods=read_pack(args.rebuild)
    stamp=now()
    out=ROOT/'results'/'poc01'/stamp
    out.mkdir(parents=True,exist_ok=False)
    try:
        head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,stderr=subprocess.DEVNULL,text=True).strip()
        changes=subprocess.check_output(['git','status','--short','--untracked-files=all','--','.'],cwd=ROOT,text=True).splitlines()
    except (OSError,subprocess.CalledProcessError):
        head,changes=None,None
    files=[Path(z.__file__) for z in (sessions,v,views,ref,nbv04,poc01)]
    files.extend([Path(__file__),ROOT/'src/fa_monbv/mathematics/coverage.py'])
    meta=dict(stage='PoC-01',source='simulation',run=stamp,head=head,worktree=changes,
              assets=info,pack_sha256=CHECK,grid_deg=GRID.tolist(),index_base=0,
              reran_rays=args.rebuild,method_version='nbv04_support_v1 + poc01_v1',
              starts=8,separation_deg=90,initial_elevation=30,budget=12,
              seed_range=[42,61],q=512,tie_seed=42,beta=1,accepted=True,error_deg=0,
              bsf='independent synthetic example; colleague proposal, BSF-A01',
              code_sha256={p.name:sha256(p.read_bytes()).hexdigest() for p in files},
              versions=dict(python=platform.python_version(),trimesh=tm.__version__,
                            numpy=np.__version__,plotly=plotly.__version__,rtree=rtree.__version__,pillow=PIL.__version__))
    stats=benchmark(foods,out)
    toy=[poc01.cheese_demo(i) for i in range(4)]
    save(out/'summary.json',dict(meta=meta,stats=stats,bsf=toy))
    presets={}
    for name in FOODS:
        for target in (('cheese','bun-top') if name=='burger' else ('cheese',)):
            cfg=dict(DEFAULT,food=name,target=target)
            x=state(foods,cfg)
            presets[name+'-'+target]=slim(x)
            save(out/('preset_'+name+'_'+target+'.json'),x)
    payload=dict(meta={k:meta[k] for k in ('run','pack_sha256','method_version')},
                 grid=GRID.tolist(),centers=[views.pose(*p,RADIUS)[0].tolist() for p in GRID],
                 models={k:render_model(f) for k,f in foods.items()},stats=stats,toy=toy,presets=presets)
    def render(token):
        return PAGE.replace('%%PAYLOAD%%',dump(payload)).replace('%%TOKEN%%',token).replace('%%PLOT%%',get_plotlyjs()).encode('utf-8')
    (out/'scene.html').write_bytes(render(''))
    print('Saved:',out/'scene.html',flush=True)
    if args.snapshot:
        return
    token=secrets.token_hex(16)
    body=render(token)
    class Local(BaseHTTPRequestHandler):
        def send_content(self,data,mime):
            self.send_response(200)
            self.send_header('Content-Type',mime+'; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Frame-Options','DENY')
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        def do_GET(self):
            if self.headers.get('Host')!=host or self.path!='/':
                return self.send_error(404)
            self.send_content(body,'text/html')
        def do_POST(self):
            if (self.path!='/compute' or self.headers.get('Host')!=host
                or self.headers.get('X-Run')!=token or self.headers.get('Origin')!='http://'+host):
                return self.send_error(403)
            try:
                n=int(self.headers.get('Content-Length',0))
                if not 0<n<=1024:
                    raise ValueError()
                cfg=json.loads(self.rfile.read(n))
                validate(cfg)
            except (ValueError,TypeError):
                return self.send_error(400)
            with LOCK:
                result=state(foods,cfg)
                result['event']=now()
                save(out/('live_'+result['event']+'.json'),result)
            self.send_content(dump(slim(result)).encode('utf8'),'application/json')
        def log_message(self,*args):
            pass
    with ThreadingHTTPServer(('127.0.0.1',0),Local) as server:
        host='127.0.0.1:'+str(server.server_port)
        print('Live: http://'+host+'/ | Ctrl+C to stop', flush=True)
        if not args.no_browser:
            webbrowser.open('http://'+host+'/')
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


PAGE=r'''<!doctype html><html lang="en" dir="ltr"><head><meta charset="utf-8">
<title>FA-MONBV · PoC-01 | Viewpoint lab</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
*{box-sizing:border-box}body{--ink:#173636;--teal:#00695c;--alt:#ab481a;--muted:#52696a;margin:0;background:#eff3f2;color:var(--ink);font:15px/1.55 Tahoma,Arial,sans-serif}
main{max-width:1420px;margin:auto;padding:20px 3.4vw}header,.line,nav,footer,.pair,.row{display:flex;align-items:center;gap:10px;justify-content:space-between;flex-wrap:wrap}
nav{justify-content:flex-start;gap:5px;border-bottom:1px solid #cadaD7;margin:12px 0 15px}nav button{background:none;border:0;border-radius:0;border-bottom:3px solid transparent;padding:9px 16px}
h1,h2,h3,p{margin:0}h1{font-size:25px}h2{font-size:18px}h3{font-size:16px}
small,p,footer{color:var(--muted);font-size:13px}bdi,.n,td{direction:ltr;unicode-bidi:isolate;font:600 14px/1.4 Consolas,monospace}
.brand{color:var(--teal);font-size:19px;letter-spacing:.6px}.badge{font-size:13px;padding:4px 11px;color:#09674d;background:#dbeee8;border-radius:20px}
button,select{font:inherit;cursor:pointer;background:white;color:var(--ink);padding:7px 10px;border:1px solid #c5d7d5;border-radius:8px;max-width:100%}
button.active,button:hover,.act{background:var(--teal);color:white;border-color:var(--teal)}nav button.active,nav button:hover{background:none;color:var(--teal);border-color:var(--teal)}
button:disabled,select:disabled{opacity:.55;cursor:default}
.card,.controls{background:#fff;border:1px solid #d8e4e0;padding:16px;border-radius:15px;min-width:0}
.controls{display:grid;grid-template-columns:1.3fr 1fr 1fr 1fr auto;gap:13px;align-items:end;padding:12px 16px}
label{font-size:13px;color:var(--muted)}select{font-size:14px;width:100%;margin-top:4px}#hint{margin:6px 4px 10px}#hint.error{color:#a03214}
.columns{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(330px,1fr);gap:14px;margin-bottom:14px;align-items:stretch}
#stage,#chart{direction:ltr}#stage{height:354px;background:#102e33;overflow:hidden;border-radius:10px}#chart{height:230px}
canvas{display:block}.pill{padding:3px 8px;border-radius:6px;background:#e2f3ee;font-size:13px;color:var(--teal)}
.map{background:#102e33;padding:13px 17px;color:white;border-color:#102e33}
.map button{border-color:#426265;background:#20434a;color:white;padding:5px 10px;font-size:13px}
.map small{color:#cde2df}.map .line{gap:7px}
.cards{display:grid;grid-template-columns:1fr 1fr;gap:11px}.choice{background:#f0f7f5;border:1px solid #d8e6e3;border-radius:12px;padding:11px;min-width:0}
.choice.b{background:#fdf4ed;border-color:#efe0d0}.choice select{color:var(--teal);font-weight:bold;margin:0 0 10px}.b select{color:var(--alt)}
.a{color:var(--teal)}.b{color:var(--alt)}.choice h2{font-size:20px}.choice bdi{font-size:16px}.choice .amount{font-size:23px;display:block;margin:4px 0}.choice .row{padding-top:7px;border-top:1px solid #c6d8d6;margin-top:8px}
.stack{display:grid;gap:12px;align-content:start}.legend{display:flex;gap:14px;flex-wrap:wrap;font-size:13px}.legend i{display:inline-block;width:9px;height:9px;border-radius:50%;margin-left:6px}
input{accent-color:var(--teal)}.steps{display:flex;gap:7px;align-items:center}#step{min-width:12px;flex:1;direction:ltr}#tick{font-size:18px}
.box{background:#edf6f3;border-radius:9px;padding:11px 14px;font-size:14px;color:#214e48}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;white-space:nowrap;text-align:left;margin:8px 0}
td,th{padding:9px 11px;border-bottom:1px solid #dee9e7}thead th{color:#546968;font-size:13px}tbody th{font-weight:500}
tr.select{background:#e3f4ed}tr.oracle{background:#fff5e6;color:#82531c}
[hidden]{display:none!important}.note{border-right:3px solid #cf8b45;background:#fff6e9;border-radius:9px;padding:12px;color:#70502c}
footer{margin-top:15px;padding:0 4px}#printout{font-size:15px;color:#234c4a;margin-top:12px}
#toy .cards .choice{padding:18px}#toy .choice h2{font-size:25px}
#toy button{min-width:50px}.math{font-size:16px;color:#17544d}
@media(max-width:1000px){.columns{grid-template-columns:1fr}#stage{height:320px}.controls{grid-template-columns:repeat(4,1fr)}#go{grid-column:1/-1}}
@media(max-width:640px){main{padding:11px 3vw}.card{padding:11px}.controls{grid-template-columns:1fr 1fr}h1{font-size:21px}h2{font-size:16px}.brand{font-size:16px}.choice .amount{font-size:19px}.choice{padding:8px}.choice bdi{font-size:14px}.choice select{padding:5px;font-size:13px}nav{gap:3px;justify-content:space-between}nav button{font-size:13px;padding:7px 3px}.cards{gap:7px}#stage{height:282px}.legend{gap:7px}.row{gap:4px}}
</style></head><body><main>
<header><div><span id="mode" class="badge"></span><h1>Where should we take the next shot?</h1></div>
<div><bdi class="brand">FA-MONBV / PoC-01</bdi><p>3 dishes · 33 poses · 12 shots per session</p></div></header>
<nav>
<button id="decisionTab">Viewpoint decision</button>
<button id="focusTab">Elevation and component</button>
<button id="benchTab">Experiment results</button>
<button id="toyTab">Cheese budget</button></nav>
<div id="config">
<div class="controls">
<label>Dish model<select id="food"></select></label>
<label>First shot azimuth<select id="start" dir="ltr"></select></label>
<label>Second shot rotation<select id="turn" dir="ltr"></select></label>
<label>Shape influence β<select id="beta" dir="ltr"></select></label>
<button id="go" class="act">Recalculate</button>
</div><p id="hint" role="status"></p></div>
<section id="decision">
<div class="columns"><div class="card map">
<div class="line"><h2 id="dish"></h2><button id="home">Initial view</button></div>
<div id="stage"></div>
<div class="legend"><span><i style="background:#43eaca"></i>Method A</span><span><i style="background:#ffaf6c"></i>Method B</span><span><i style="background:#abc4cb"></i>Shared start</span><span><i style="background:#c5a5ff"></i>Same decision</span></div>
</div>
<div class="card stack"><div class="line"><h2>Compare two paths</h2><span class="pill" id="same"></span></div>
<div class="cards">
<div class="choice a"><select aria-label="Method A" id="m0"></select><div id="pick0"></div></div>
<div class="choice b"><select aria-label="Method B" id="m1"></select><div id="pick1"></div></div></div>
<div class="line"><strong>Shot number</strong><bdi id="tick"></bdi></div>
<div class="steps"><button id="prev">Previous</button><input id="step" type="range" min="3" max="12" value="3" aria-label="Shot number"><button id="next">Next</button></div>
<p id="context"></p></div></div>
<div class="card"><div class="line"><h2>Coverage curves for both sessions</h2><small>Area under the curve from shot 2 to 12</small></div>
<div id="chart"></div><p>Coverage is measured over the observable surface of the dish on the fixed grid. Shot gain is measured after the decision.</p></div></section>
<section id="focus" class="stack" hidden>
<div class="card stack"><div class="line"><h2>Why did the algorithm choose this elevation?</h2><span class="pill">Third shot only</span></div>
<p id="slice"></p><div class="scroll"><table><thead><tr><th>Elevation</th><th>Total support</th><th>Overlap</th><th>Score</th><th>Actual gain (pp)</th></tr></thead><tbody id="bands"></tbody></table></div>
<div class="box">Score = Total support − Overlap. We select the highest score before consulting the reference. The last column shows the actual gain in the simulation.</div>
</div>
<div class="card stack" id="manual">
<div class="line"><h2>Manual component guidance</h2><div><button id="cheese">Cheese</button> <button id="bun-top">Top bun</button></div></div>
<p id="rule"></p><div class="scroll"><table><thead><tr><th>Method</th><th>Azimuth / Elevation</th><th>Component before</th><th>Component after</th><th>Component gain (pp)</th><th>Dish gain (pp)</th></tr></thead><tbody id="targets"></tbody></table></div>
<p class="note">This manual rule requests one extra shot. The model does not identify components automatically. Triangle IDs are used only after viewpoint selection to measure the result.</p></div>
<div id="other" class="box">Select the burger to try manual guidance for cheese and the top bun. Elevation comparisons are available for all dishes.</div>
</section>
<section id="bench" class="stack" hidden>
<div class="card stack"><div class="line"><h2>Baseline experiment · Mean AUC %</h2><span class="pill">648 simulated sessions</span></div>
<p>8 starts per dish, elevation 30° and azimuth difference 90°, β = 1. 20 random seeds per start. This table stays fixed when the viewer inputs change.</p>
<div class="scroll"><table><thead><tr><th>Method</th><th>Burger</th><th>Sandwich</th><th>Cupcake</th></tr></thead><tbody id="table"></tbody></table></div>
<div id="diag" class="box"></div>
<p>The greedy oracle is used only for evaluation. All three food types come from one model collection. All shots are accepted in this simulation.</p>
<p class="note">Pizza was excluded because some grazing rays remained unresolved. It was not scored as zero.</p></div>
</section>
<section id="toy" class="stack" hidden>
<div class="card stack"><div class="line"><h2>Are there enough attempts to capture the cheese?</h2><span class="pill">Independent toy example · BSF</span></div>
<p>Assume that documenting one cheese landmark requires both images L and R together and that they meet the triangulation requirement. Shot T for the bun satisfies neither requirement. Each attempt succeeds and costs one unit.</p>
<div class="line"><strong>Remaining attempts B</strong><div id="budgets" dir="ltr"></div><bdi class="math" id="slack"></bdi></div>
<div class="cards"><div class="choice b"><small>Highest immediate utility</small><h2 id="greedy"></h2></div><div class="choice a"><small>Best feasible option</small><h2 id="safe"></h2></div></div>
<div class="scroll"><table><thead><tr><th>Option</th><th>Hypothetical utility</th><th>Remaining slack</th><th>Can the pair still be completed?</th></tr></thead><tbody id="alternatives"></tbody></table></div>
<p id="reason" class="box"></p><p>Budget feasibility idea proposed by our colleague. This teaching example assumes a fixed pair, no errors and no motion constraints. Further development is part of P1.</p>
</div></section>
<footer><span>Geometry source · Kenney Food Kit / CC0 · Simulation only, no real photographs</span><bdi id="run"></bdi></footer>
<details class="card" style="margin-top:12px"><summary>Presenter notes</summary>
<div id="printout" lang="en">We compare two camera decisions from the same starting point. The algorithm uses only prior observations. After each choice, we measure the newly visible area. In the cheese example, the user manually selects the target. This demonstration does not establish automatic recognition or better performance on real food.</div></details>
</main>
<script>%%PLOT%%</script><script>
const D=%%PAYLOAD%%, token='%%TOKEN%%', live=!!token, $=id=>document.getElementById(id);
let data=D.presets['burger-cheese'],target='cheese',tab='decision',epoch=0,busy=false;
const labels={burger:'Cheeseburger',sandwich:'Sandwich',cupcake:'Cupcake'};
const names={mad:'Farthest direction',support:'Geometric support',shape:'Shape-weighted support',constant:'Fixed side preference',az_gap:'Azimuth gap',fixed:'Fixed path',random:'Random',oracle:'Greedy oracle'};
const methods=Object.keys(names),foods=Object.keys(labels);
const pc=(x,n=2)=>(100*x).toFixed(n),per=x=>pc(x)+'%',angle=i=>D.grid[i].join('° / ')+'°';
const range=n=>Array.from({length:n},(_,i)=>i);
function fill(id,arr){$(id).innerHTML=arr.map(([v,k])=>'<option value="'+v+'">'+k+'</option>').join('')}
fill('food',Object.entries(labels));fill('start',range(8).map(i=>[i,i*45+'°']));
fill('turn',range(7).map(i=>[i+1,'+'+(i+1)*45+'°']));fill('beta',[0,.5,1,2,4].map(i=>[i,i]));
$('turn').value='2';$('beta').value='1';
for(const id of ['m0','m1'])fill(id,Object.entries(names));
$('m0').value='mad';$('m1').value='support';
$('mode').textContent=live?'Live computation · local Python':'Saved replay · Offline';
$('run').textContent=D.meta.run;
for(const id of ['start','turn','beta'])$(id).disabled=!live;
$('go').hidden=!live;
const eye=()=>({eye:{x:-.62,y:.82,z:.48},up:{x:0,y:0,z:1}});
const options={responsive:true,displayModeBar:false,scrollZoom:true};
function marker(i,txt,col,big){
 const p=D.centers[i];
 return {type:'scatter3d',mode:'lines+markers+text',x:[0,p[0]],y:[0,p[1]],z:[0,p[2]],text:['',txt],textposition:'top center',textfont:{color:col,size:15},
 line:{width:big?5:2,color:col,dash:big?'solid':'dash'},marker:{size:[0,big?7:4],color:col},hovertemplate:angle(i)+'<extra></extra>'}
}
function decision(){
 if(tab!=='decision')return;
 const cfg=data.cfg,t=+$('step').value,ids=[$('m0').value,$('m1').value];
 const rows=ids.map(id=>data.runs[id]),js=rows.map(r=>r.path[t-1]);
 const trace=[D.models[cfg.food],...data.pair.map((j,i)=>marker(j,String(i+1),'#abc4cb',false))];
 if(js[0]===js[1])trace.push(marker(js[0],'A + B','#c5a5ff',true));
 else trace.push(marker(js[0],'A','#43eaca',true),marker(js[1],'B','#ffaf6c',true));
 const bg='#102e33', axis={range:[-1.7,1.7],visible:false,autorange:false};
 Plotly.react('stage',trace,{paper_bgcolor:bg,margin:{t:0,l:0,r:0,b:0},showlegend:false,
 scene:{uirevision:'same',camera:eye(),bgcolor:bg,xaxis:axis,yaxis:{...axis},zaxis:{...axis,range:[-.9,1.8]},aspectmode:'data',dragmode:'turntable'}},options);
 $('dish').textContent=labels[cfg.food]+' · '+D.stats[cfg.food].reachable+' observable samples';
 $('tick').textContent=t+' / 12';
 $('same').textContent=js[0]===js[1]?'Same pose':'Different poses';
 $('prev').disabled=t<=3;$('next').disabled=t>=12;
 $('context').textContent=t===3?'Both methods share the same history. Regret compares each choice with the highest immediate gain in the same state.':'After the third shot, each path has its own history. The plot shows the start and current pose for each method.';
 if(ids.includes('oracle'))$('context').textContent+=' The greedy oracle uses the full surface for evaluation only.';
 const curves=rows.map((r,i)=>{
  const s=r.steps[t-3],nm=names[ids[i]];
  const block=(k,v)=>'<div class="row"><small>'+k+'</small><bdi>'+v+'</bdi></div>';
  $('pick'+i).innerHTML='<h2><bdi>#'+(s.j+1)+' · '+angle(s.j)+'</bdi></h2><small>Coverage gain (pp)</small><bdi class="amount">+'+pc(s.gain)+'</bdi>'+block('After shot',per(r.curve[t-2]))+block('Regret (pp)',pc(s.regret))+block('AUC',per(r.auc));
  return {type:'scatter',mode:'lines+markers',name:nm, x:range(11).map(x=>x+2),y:r.curve.map(x=>x*100),line:{color:i?'#b74e18':'#087366',width:3,dash:i?'dash':'solid'},marker:{size:7},hovertemplate:'%{y:.2f}%<extra>'+nm+'</extra>'}
 });
 Plotly.react('chart',curves,{margin:{l:48,r:16,t:9,b:28},showlegend:false,font:{family:'Tahoma,Arial',color:'#4a6565'},xaxis:{dtick:1,range:[1.8,12.2],fixedrange:true,gridcolor:'#edf2f1'},yaxis:{range:[0,104],ticksuffix:'%',fixedrange:true,gridcolor:'#e6ecec'},
 shapes:[{type:'line',x0:t,x1:t,y0:0,y1:101,line:{color:'#5e7976',dash:'dot',width:1.5}}]},options);
}
function detail(){
 const v=data.vertical,chosen=data.runs.support.path[2],m=data.manual;
 $('slice').textContent='Fixed azimuth '+D.grid[chosen][0]+'° chosen by geometric support. The highlighted row shows the decision. Scores are not coverage percentages.';
 $('bands').innerHTML=v.map(s=>'<tr class="'+(s.j===chosen?'select':'')+'"><th>'+D.grid[s.j][1]+'°</th>'+[s.total.toFixed(5),s.overlap.toFixed(5),s.score.toFixed(5),pc(s.gain)].map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('');
 $('manual').hidden=!m;$('other').hidden=!!m;
 if(!m)return;
 for(const id of ['cheese','bun-top'])$(id).classList.toggle('active',m.target===id);
 $('rule').textContent=m.target==='cheese'?'Manual request for the cheese layer. Limit candidates to elevations up to 20°, which means 10° on this grid.':'Manual request for the top bun. Limit candidates to elevations of 50° or higher.';
 $('targets').innerHTML=m.rows.map((s,i)=>'<tr class="'+(i?'select':'')+'"><th>'+(i?'Manual request':'General support')+'</th>'+[angle(s.j),per(s.component[0]),per(s.component[2]),pc(s.component[1]),pc(s.whole[1])].map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('');
}
function summary(){
 $('table').innerHTML=methods.map(m=>'<tr class="'+(m==='mad'?'select':m==='oracle'?'oracle':'')+'"><th>'+names[m]+'</th>'+foods.map(f=>'<td>'+pc(D.stats[f].table[m].auc,3)+'</td>').join('')+'</tr>').join('');
 $('diag').textContent='Paths matching when a fixed side preference replaces the shape measurement · '+foods.map(f=>labels[f]+' '+D.stats[f].matches+'/8').join('  |  ')+'. This experiment shows no added benefit from measuring shape.';
}
function toy(b){
 const r=D.toy[b],n={T:'Top of burger',L:'Left side of cheese',R:'Right side of cheese'};
 for(const i of range(4))$('b'+i).classList.toggle('active',i===b);
 $('slack').textContent='Slack = '+b+' − 2 = '+r.slack;
 $('greedy').textContent=n[r.greedy]||'No attempts';$('safe').textContent=n[r.choice]||'No feasible option';
 $('alternatives').innerHTML=Object.keys(n).map(i=>'<tr class="'+(i===r.choice?'select':'')+'"><th>'+i+' · '+n[i]+'</th><td>'+r.utility[i]+'</td><td>'+(b?r.after[i]:'—')+'</td><th>'+(r.after[i]>=0?'Yes':'No')+'</th></tr>').join('');
 $('reason').textContent=['The budget ran out before the pair was complete.','One shot cannot complete the pair.','If we choose T only one shot will remain. Choose L then R.','One spare attempt. You can choose T then capture L and R.'][b];
}
function openTab(t){
 tab=t;for(const k of ['decision','focus','bench','toy']){$(k).hidden=t!==k;$(k+'Tab').classList.toggle('active',t===k)}
 $('config').hidden=['toy','bench'].includes(t);
 if(tab==='decision'){decision();requestAnimationFrame(()=>{Plotly.Plots.resize($('stage'));Plotly.Plots.resize($('chart'))})}
 if(tab==='focus')detail();
}
async function update(){
 const i=++epoch,food=$('food').value;
 const cfg={food,start:+$('start').value,turn:+$('turn').value,beta:+$('beta').value,target:food==='burger'?target:'cheese'};
 $('hint').className='';$('hint').textContent='Computing new decisions…';
 $('go').disabled=true;
 for(const k of ['decision','focus'])$(k).style.visibility='hidden';
 try{
  let fresh;
  if(live){
   const res=await fetch('/compute',{method:'POST',headers:{'X-Run':token,'Content-Type':'application/json'},body:JSON.stringify(cfg)});
   if(!res.ok)throw Error('HTTP '+res.status);
   fresh=await res.json()
  }else fresh=D.presets[food+'-'+cfg.target];
  if(i!==epoch)return;
  data=fresh;
  $('step').value=3;
  $('hint').textContent=(live?'Recomputed and saved the session. ':'Saved view. To change the starting angles, run Python. ')+'Starting azimuths '+data.pair.map(j=>D.grid[j][0]+'°').join(' and ')+' at elevation 30°. Fixed side preference always uses β = 1.';
  if(live)$('run').textContent=data.event;
  for(const k of ['decision','focus'])$(k).style.visibility='visible';
  decision();detail();
 }catch(e){if(i===epoch){$('hint').className='error';$('hint').textContent='Unable to update the decision. Check the Python console and recalculate.'}}
 finally{if(i===epoch)$('go').disabled=false}
}
for(const k of ['decision','focus','bench','toy'])$(k+'Tab').onclick=()=>openTab(k);
for(const k of ['food','start','turn','beta'])$(k).onchange=update;
for(const k of ['cheese','bun-top'])$(k).onclick=()=>{target=k;update()};
for(const k of ['m0','m1'])$(k).onchange=decision;
$('step').oninput=decision;$('go').onclick=update;$('prev').onclick=()=>{$('step').stepDown();decision()};
$('next').onclick=()=>{$('step').stepUp();decision()};$('home').onclick=()=>Plotly.relayout('stage',{'scene.camera':eye()});
$('budgets').innerHTML=range(4).map(n=>'<button id="b'+n+'">'+n+'</button>').join(' ');
for(const i of range(4))$('b'+i).onclick=()=>toy(i);
summary();toy(2);$('decisionTab').classList.add('active');update();
</script></body></html>'''

if __name__=='__main__':
    main()
