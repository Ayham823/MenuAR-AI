"""Local NBV-04 experiment driver. No policy logic and no network access.

Run with --reference <.../results/nbv03/RUN/reference.npz>.
Optional --no-browser. The HTML replays all stored runs without an HTTP server.
"""
import argparse
import base64
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import platform
import subprocess
import sys
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
import numpy as np
import PIL
from PIL import Image, ImageDraw
import plotly
from plotly.offline import get_plotlyjs
import rtree
import trimesh
from fa_monbv.simulation import reference_scene as ref
from fa_monbv.geometry import views
from fa_monbv.evaluation import visibility, sessions
from fa_monbv.algorithms import nbv04

SEEDS = list(range(42, 62))
STARTS = [[8 + i, 8 + (i + 2) % 8] for i in range(8)]
METHODS = (*nbv04.METHODS, 'oracle')
SETTINGS = dict(budget=12, beta=1.0)
GRID = visibility.protocol()
FORMAT = 'reachable_area_fraction_v1'


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def read_reference(path, scene):
    meta = json.loads(path.with_name('scene.json').read_text(encoding='utf-8-sig'))
    if meta.get('reference_sha256') != digest(path):
        raise ValueError('NBV-03 reference checksum mismatch')
    for key, value in dict(stage='NBV-03',source='simulation',asset_sha256=ref.SHA256,
                           seed=ref.SEED,metric=FORMAT,hfov_deg=70.,radius=1.,size=[640,480],
                           camera_error=0,accepted=True,eps=1e-6).items():
        if meta.get(key) != value:
            raise ValueError('Unexpected reference field: ' + key)
    with np.load(path, allow_pickle=False) as z:
        masks, w = z['masks'], z['weights']
        np.testing.assert_array_equal(z['poses'], GRID)
        np.testing.assert_array_equal(z['face_ids'], scene.face_ids)
        np.testing.assert_allclose(z['points'],scene.points,atol=1e-11,rtol=0)
        np.testing.assert_array_equal(visibility.fixed_target(masks), z['target'])
        np.testing.assert_array_equal(w, visibility.sample_weights(scene.mesh,scene.face_ids))
    if masks.shape != (33,4096) or masks.any(axis=0).sum() != 1197:
        raise ValueError('Incorrect NBV-03 grid or masks')
    return masks, w


def capture(scene, i, radius):
    """Sensor adapter: opaque foreground only. No IDs, points, or depth go to Planner."""
    c, r = views.pose(*GRID[i],radius)
    uv, _ = views.project(scene.mesh.vertices,c,r)
    if not np.isfinite(uv).all():
        raise ValueError('Unsupported simulated camera')
    im = Image.new('1', (640,480))
    pen = ImageDraw.Draw(im)
    for vertices in uv[scene.mesh.faces]:
        pen.polygon(vertices.ravel().tolist(), fill=1)
    return np.asarray(im)


def preview(mask):
    out=BytesIO()
    im=Image.fromarray(mask).convert('L').resize((160,120))
    im.save(out,format='PNG')
    return base64.b64encode(out.getvalue()).decode('ascii')


def describe(rows):
    times = [s['ms'] for x in rows for s in x['steps'] if s['ms'] is not None]
    return dict(n=len(rows), auc=float(np.mean([x['auc'] for x in rows])),
                final=float(np.mean([x['curve'][-1] for x in rows])),
                regret=float(np.mean([s['regret'] for x in rows for s in x['steps']])),
                move=float(np.mean([sum(s['move'] for s in x['steps']) for x in rows])),
                ms_p50_p95=np.percentile(times,[50,95]).tolist() if times else None)


def experiment(scene, radius, masks, w, plan, out):
    target=visibility.fixed_target(masks)
    captures={}
    values={}
    def observe(i):
        if i not in values:
            captures[i]=capture(scene,i,radius)
            values[i]=nbv04.ratio(captures[i])
        return values[i]
    all_runs, stats={},{}
    for method in METHODS:
        reps=SEEDS if method=='random' else SEEDS[:1]
        rows=[]
        for a,start in enumerate(STARTS):
            for seed in reps:
                row=sessions.run(plan,method,start,masks,w,observe,seed=seed,**SETTINGS)
                row.update(start=a,seed=seed)
                rows.append(row)
        all_runs[method]=rows
        stats[method]=describe(rows)
        print(f"{method:8s} | AUC={stats[method]['auc']:.3%} | C12={stats[method]['final']:.3%}",flush=True)
    for k,start in enumerate(STARTS):
        off=sessions.run(plan,'shape',start,masks,w,observe,beta=0)
        base=all_runs['support'][k]
        if off['path']!=base['path'] or off['curve']!=base['curve']:
            raise RuntimeError('Beta=0 regression')
        if any(a['raw']!=b['raw'] for a,b in zip(off['steps'],base['steps'],strict=True)):
            raise RuntimeError('Beta=0 score mismatch')
    control=None
    if radius==1.5:
        constant=[sessions.run(plan,'shape',start,masks,w,lambda i:1.,**SETTINGS)
                  for start in STARTS]
        matches=sum(a['path']==b['path'] for a,b in zip(constant,all_runs['shape'],strict=True))
        control=dict(h=1.0,exact_matches=matches,stats=describe(constant),runs=constant)
        print(f"Diagnostic h=1 | matching shape paths: {matches}/{len(STARTS)}",flush=True)
    saved=out/f'inputs_{radius:g}.npz'
    np.savez_compressed(saved,masks=masks,weights=w,target=target,poses=GRID,
                        **{f'silhouette_{i}':img for i,img in captures.items()})
    return dict(fixed_side_control=control,radius=radius,reachable=int(target.sum()),mass=float(w[target].sum()),
                inputs=saved.name,inputs_sha256=digest(saved),beta_zero_verified=True,
                stats=stats,observed_ratios=values,
                silhouettes={i:preview(img) for i,img in captures.items()},runs=all_runs)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--reference',type=Path,required=True)
    ap.add_argument('--no-browser',action='store_true')
    args=ap.parse_args()
    plan=nbv04.Planner(GRID)
    scene=ref.build_reference(ROOT/'workspace'/'assets'/ref.ASSET)
    masks,w=read_reference(args.reference,scene)
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
    out=ROOT/'results'/'nbv04'/stamp
    out.mkdir(exist_ok=False,parents=True)
    try:
        head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True,stderr=subprocess.DEVNULL).strip()
    except (OSError,subprocess.CalledProcessError):
        head=None
    files=[__file__,nbv04.__file__,sessions.__file__,visibility.__file__,views.__file__,
           ref.__file__,ROOT/'src/fa_monbv/mathematics/coverage.py']
    meta=dict(run=stamp,stage='NBV-04',source='simulation',asset=ref.FAMILY,asset_sha256=ref.SHA256,
              seed=ref.SEED,samples=ref.SAMPLES,metric=FORMAT,reference_run=args.reference.parent.name,
              reference_sha256=digest(args.reference),head=head,hashes={Path(k).name:digest(k) for k in files},
              policy='nbv04_support_v1',positions_deg=GRID.tolist(),starts=STARTS,index_base=0,
              random_seeds=SEEDS,settings=SETTINGS,accepted=True,error_deg=0,
              q=512,hfov_deg=70.,size=[640,480],tie_seed=42,
              shape='past only, synthetic foreground, elevation <=30, reject border, median H/W clipped to [0,1], beta=1 exploratory',
              timing='decide only, excludes feature extraction and reference',
              versions=dict(python=platform.python_version(),numpy=np.__version__,pillow=PIL.__version__,
                            rtree=rtree.__version__,plotly=plotly.__version__,trimesh=trimesh.__version__))
    print('1/2 | NBV-03 reference | r=1.0')
    result=[experiment(scene,1.,masks,w,plan,out)]
    print('2/2 | New independent reference | r=1.5',flush=True)
    new=[]
    for i,p in enumerate(GRID):
        new.append(visibility.trace(scene,*p,radius=1.5)[1])
        if (i+1)%8==0 or i==32:
            print(f'Rays: {i+1}/33',flush=True)
    result.append(experiment(scene,1.5,np.stack(new),w,plan,out))
    data=dict(meta=meta,experiments=result)
    dump=lambda x:json.dumps(x,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    (out/'sessions.json').write_text(dump(data),encoding='utf-8')
    for exp in result:
        if exp['fixed_side_control'] is not None:
            exp['fixed_side_control'].pop('runs')
    (out/'summary.json').write_text(json.dumps(dict(meta=meta,experiments=[
        {k:v for k,v in x.items() if k not in ('runs','silhouettes')} for x in result]),
        ensure_ascii=False,allow_nan=False,indent=2),encoding='utf-8')
    for x in result:
        for rows in x['runs'].values():
            for row in rows:
                for step in row['steps']:
                    for key in ['left','reference','raw']:
                        step.pop(key)
    html=out/'scene.html'
    html.write_text(PAGE.replace('%%DATA%%',dump(data)).replace('%%PLOT%%',get_plotlyjs()),encoding='utf-8')
    print(html)
    if not args.no_browser:
        webbrowser.open(html.as_uri())


PAGE = r'''<!doctype html><html dir="rtl" lang="ar"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FA-MONBV · NBV-04 | مقارنة قرارات التصوير</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#eef3f2;font:15px/1.55 Tahoma,Arial,sans-serif;color:#163d3c}
main{max-width:1430px;margin:auto;padding:19px 3vw 30px}header,.bar,.line,.box,.name,footer{display:flex;gap:12px;align-items:center;justify-content:space-between;flex-wrap:wrap}
h1,h2,p{margin:0}h1{font-size:25px;margin-top:2px}h2{font-size:16px}.tag,.section{color:#0b6b5d}.tag{background:#d9ede5;border-radius:7px;padding:4px 10px;font-size:13px}
small,p,footer{font-size:13px;color:#516e6c}bdi,time,td,.num{font:600 14px/1.5 Consolas,monospace;direction:ltr;unicode-bidi:isolate}
.brand{font-size:19px;letter-spacing:1px}.card,.bar{background:white;border:1px solid #d9e3e2;border-radius:15px;padding:16px;min-width:0}
.bar{margin-top:13px;padding:12px 16px}.bar label{flex:1;min-width:120px}.bar #radlab{flex:1.45}
select,button{font:inherit;cursor:pointer;padding:6px 9px;color:#193c3a;background:white;border:1px solid #cbdcd9;border-radius:7px;max-width:100%}
select{width:100%;display:block;margin-top:4px}button:hover,button.active{background:#075f54;color:white}input{accent-color:#007965}
.layout{display:grid;grid-template-columns:minmax(0,1fr) 335px;gap:14px;margin:14px 0}.section{font-size:13px;font-weight:bold}
.metrics{display:grid;grid-template-columns:repeat(3,1fr);gap:11px;margin-top:10px}.metrics div{min-width:0;padding:9px 13px;border-radius:10px;background:#eef5f3}
.metrics bdi{display:block;font-size:22px}.metrics .primary{color:#fff;background:#086358}.primary small{color:#c5ede3}
#plot{direction:ltr;height:248px;margin:7px 0}#timeline{display:flex;align-items:center;gap:9px}#step{min-width:0;flex:1;direction:ltr}aside{display:flex;flex-direction:column;gap:11px}.dark{background:#113536;border-radius:12px;color:#fff;padding:13px}
.dark small{color:#badad7}.dark bdi{font-size:18px;color:#79f2ce}.dark .line{padding:3px 0}.next{border-bottom:1px solid #456a69;margin-bottom:5px;padding-bottom:6px!important}
#history{display:flex;direction:ltr;flex-wrap:wrap;gap:5px}#history span{padding:3px 6px;background:#edf2f0;border-radius:5px}
#history .active{background:#096658;color:white}#history .future{color:#778c8b;opacity:.59}.img{background:#122f31;border-radius:8px;width:106px;flex:none}.imagepanel{display:flex;gap:10px;align-items:center}
#note{padding-top:6px;border-top:1px solid #d9e3e2}
.scroll{overflow-x:auto}table{margin:7px 0;border-collapse:collapse;width:100%;text-align:right;white-space:nowrap}
td,th{border-bottom:1px solid #e4eceb;padding:6px 9px}thead th{font-size:13px;color:#597370}tbody tr.live{background:#e0f4ec}
tbody tr.ref{color:#815813;background:#fff9ed}tbody th{font-weight:500}
footer{margin-top:12px}.circle{display:inline-block;width:10px;height:10px;border-radius:50%;margin-left:6px}
@media(max-width:925px){.layout{grid-template-columns:1fr}.metrics bdi{font-size:19px}#plot{height:265px}}
@media(max-width:580px){body{font-size:14px}.card{padding:10px}.metrics{gap:4px}.metrics div{padding:7px}.metrics bdi{font-size:16px}.metrics small{font-size:11px}.bar label,.bar #radlab{flex:1 0 43%;min-width:0}h1{font-size:21px}.brand{font-size:16px}.line{gap:4px}}
</style></head><body><main>
<header><div><span class="tag">محاكاة محفوظة · برغر واحد</span><h1>أيّ زاوية نختار للصورة التالية؟</h1></div>
<div><bdi class="brand">FA-MONBV / NBV-04</bdi><p>صورتان أوليتان · 10 قرارات · 33 موضعًا</p></div></header>
<div class="bar">
<label id="radlab">بروتوكول القياس<select id="radius"><option value="0">المسافة 1 · مرجع NBV-03</option><option value="1">المسافة 1.5 · مرجع مستقل</option></select></label>
<label>سمت اللقطتين الأوليين<select id="start" dir="ltr"></select></label>
<label>طريقة الاختيار<select id="left"></select></label>
<label>المقارنة مع<select id="right"></select></label>
<label>بذرة العشوائي<select id="seed" dir="ltr"></select></label>
</div>
<div class="layout">
<section class="card">
<div class="line"><h2>تغطية الجلسة المختارة</h2><small id="target"></small></div>
<div class="metrics"><div><small>التغطية السابقة</small><bdi id="before"></bdi></div><div class="primary"><small>المنفعة · نقطة مئوية</small><bdi id="gain"></bdi></div><div><small>بعد الالتقاط</small><bdi id="after"></bdi></div></div>
<div id="plot"></div>
<div class="line"><span id="legend"></span><bdi id="shot"></bdi></div>
<div id="timeline"><button id="prev">السابق</button><input aria-label="رقم اللقطة" id="step" type="range" min="3" max="12" value="3" step="1"><button id="next">التالي</button></div>
</section>
<aside class="card"><div class="line"><h2 id="choice"></h2><button id="reset">إعادة ضبط</button></div>
<div class="dark"><div class="line next"><small>الموضع المختار</small><bdi id="pose"></bdi></div>
<div class="line"><small>السمت / الارتفاع</small><bdi id="ang"></bdi></div>
<div class="line"><small>الندم الفوري · نقطة مئوية</small><bdi id="regret"></bdi></div>
<div class="line"><small>زاوية الحركة</small><bdi id="move"></bdi></div></div>
<div><small>تسلسل أرقام المواضع من اليسار إلى اليمين</small><div class="num" id="history"></div></div>
<div class="imagepanel"><img id="img" class="img" alt="قناع الصورة الأولى في المحاكاة"><div><strong>ظلّ اللقطة الأولى</strong><p id="signal"></p></div></div>
<p id="note"></p></aside></div>
<section class="card"><div class="line"><h2>متوسط الأداء عبر البدايات الثماني</h2><small>لكل بداية 20 بذرة للعشوائي · النسب من 0 إلى 100</small></div>
<div class="scroll"><table><thead><tr><th>الطريقة</th><th>الجلسات</th><th>AUC %</th><th>التغطية النهائية %</th><th>متوسط الندم (ن.م.)</th><th>مجموع الحركة °</th></tr></thead><tbody id="rows"></tbody></table></div>
<p id="control" style="margin:4px 0 8px;color:#075f54"></p><p>تُحسب الحركة للقرارات العشرة بعد البداية. يُستخدم المرجع الجشع للتقييم فقط، ويختار أفضل زيادة فورية من السطح المخفي. لكل مسافة هدف مستقل.</p>
</section>
<footer><span>تُحسب هذه النتائج في Python. تغيّر عناصر التحكم الجلسة المعروضة، ولا تعيد تشغيل الخوارزمية.</span><bdi>Kenney Food Kit · CC0 / 640 × 480</bdi></footer>
</main><script>%%PLOT%%</script><script>
const data=%%DATA%%,M=data.meta,$=id=>document.getElementById(id);
const names={mad:'أبعد اتجاه',support:'الدعم الهندسي',shape:'الدعم مع الشكل',az_gap:'فجوة السمت',fixed:'المسار الثابت',random:'عشوائي',oracle:'المرجع الجشع'};
const fill=(k,opts)=>$(k).innerHTML=opts.map(([v,t])=>'<option value="'+v+'">'+t+'</option>').join('');
for(const k of ['left','right'])fill(k,Object.entries(names));
fill('start',M.starts.map(([i,j],a)=>[a,M.positions_deg[i][0]+'° → '+M.positions_deg[j][0]+'°']));
fill('seed',M.random_seeds.map(s=>[s,s]));
const pct=x=>(100*x).toFixed(2),colors=['#027565','#bf541a'];
let drawn=false;
function render(){
 const d=data.experiments[+$('radius').value],k=$('left').value,c=$('right').value,t=+$('step').value;
 const get=m=>d.runs[m].find(r=>r.start===+$('start').value&&(m!=='random'||r.seed===+$('seed').value));
 $('seed').disabled=k!=='random'&&c!=='random';
 const r=get(k),s=r.steps[t-3],a=r.path[0],loc=M.positions_deg[s.j];
 $('target').textContent='الهدف ثابت · '+d.reachable+' عينة قابلة للرصد';
 $('before').textContent=pct(r.curve[t-3])+'%';$('gain').textContent='+'+pct(s.gain);$('after').textContent=pct(r.curve[t-2])+'%';
 $('shot').textContent=t+' / 12';$('choice').textContent=names[k];$('pose').textContent='#'+(s.j+1);$('ang').textContent=loc.join('° / ')+'°';
 $('regret').textContent=pct(s.regret);$('move').textContent=s.move.toFixed(2)+'°';
 $('history').innerHTML=r.path.map((j,i)=>'<span class="'+(i===t-1?'active':i>=t?'future':'')+'">'+(j+1)+'</span>').join('');
 $('img').src='data:image/png;base64,'+d.silhouettes[a];
 $('signal').textContent=d.observed_ratios[a]===null?'القناع مقطوع. تُستبعد هذه الإشارة.':'قناع كامل. نسبة الارتفاع إلى العرض '+d.observed_ratios[a].toFixed(3);
 $('note').textContent=k==='shape'?(s.h===null?'لا تتوفر إشارة موثوقة. نستخدم الدعم الهندسي بأوزان متساوية.':'من الصور المقبولة فقط، قيمة إشارة الشكل h = '+s.h.toFixed(3)+'، والوزن β = 1.'):(k==='oracle'?'مرجع تقييمي يعرف السطح المخفي. لا يصلح للتوجيه المباشر.':'لا يستخدم القرار قناع الطعام. حُسبت المنفعة والندم بعد اختيار الزاوية.');
 const keys=[...new Set([k,c])];
 const series=keys.map((m,i)=>({x:Array.from({length:11},(_,z)=>z+2),y:get(m).curve.map(x=>100*x),name:names[m],mode:'lines+markers',line:{width:3,color:colors[i],dash:i?'dash':'solid'},marker:{size:7},hovertemplate:'%{x} · %{y:.2f}%<extra></extra>'}));
 $('legend').innerHTML=keys.map((m,i)=>'<span><i class="circle" style="background:'+colors[i]+'"></i>'+names[m]+' &nbsp; </span>').join('');
 const layout={showlegend:false,margin:{l:47,t:10,r:16,b:31},font:{family:'Tahoma,Arial',color:'#486461'},xaxis:{range:[1.8,12.2],dtick:1,fixedrange:true,gridcolor:'#edf2f1'},yaxis:{range:[0,103],dtick:20,ticksuffix:'%',fixedrange:true,gridcolor:'#e4edeb'},shapes:[{type:'line',x0:t,x1:t,y0:0,y1:101,line:{color:'#456d6a',width:1.5,dash:'dot'}}]};
 if(!drawn){Plotly.newPlot('plot',series,layout,{responsive:true,displayModeBar:false});drawn=true}else Plotly.react('plot',series,layout,{responsive:true,displayModeBar:false});
 $('control').textContent=d.fixed_side_control?'اختبار إضافي عند تثبيت h = 1 دون قياس الشكل. تطابقت المسارات مع طريقة الشكل في '+ d.fixed_side_control.exact_matches+' من أصل 8 بدايات.':'عدم توفر قناع صالح يؤدي إلى استخدام الأوزان المتساوية.';
 $('rows').innerHTML=Object.entries(names).map(([m,name])=>{const y=d.stats[m];return '<tr class="'+(m==='oracle'?'ref':m===k?'live':'')+'"><th>'+name+'</th>'+[y.n,pct(y.auc),pct(y.final),pct(y.regret),y.move.toFixed(1)].map(x=>'<td>'+x+'</td>').join('')+'</tr>'}).join('');
 $('prev').disabled=t<=3;$('next').disabled=t>=12
}
function reset(){$('radius').value=0;$('left').value='mad';$('right').value='support';$('start').value=0;$('seed').value=42;$('step').value=3;render()}
for(const id of ['left','right','radius','start','seed']) $(id).onchange=render;
$('step').oninput=render;$('reset').onclick=reset;
$('prev').onclick=()=>{$('step').stepDown();render()};$('next').onclick=()=>{$('step').stepUp();render()};reset()
</script></body></html>'''

if __name__=='__main__':
    main()
