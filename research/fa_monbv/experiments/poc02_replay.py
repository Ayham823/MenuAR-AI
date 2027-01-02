"""PoC-02. Offline comparison. No rebuild unless --build. Outputs under results/poc02."""
import argparse, sys, subprocess, io, base64, csv, hashlib, os, statistics, json
from datetime import datetime, timezone
from pathlib import Path
import nbv052_bridge as b
from nbv052_bridge import check, load, save, sha, dump, write, validate, POOL, TEST

HERE = Path(__file__).resolve()
ROOT = HERE.parents[1]
OUT = ROOT/'results'/'poc02'
ANCHOR = 'B12-9062026adda17ab7'
CSV = ROOT/'results/nbv06/20270102T125526_377091Z/policies.csv'

def digest(x):
    return hashlib.sha256(dump(x).encode()).hexdigest()

def read_plan(folder):
    m = load(folder/'plan.json')
    check(folder.name == 'B%d-%s'%(m['budget'],digest(m)[:16]) and
          m['stage']=='NBV-05.2' and m['tests']==TEST and m['pool']==POOL
          and len(m['frames'])==90 and len(m['angles'])==81 and m['hashes'],
          'Invalid archived plan '+str(folder))
    return m

def same(m, base):
    def fixed(d):
        return {k:v for k,v in d['hashes'].items()
                if '/src/fa_monbv/' not in k.replace(chr(92),'/').lower()}
    keys='frames tests pool angles options run cv numpy_engine engine_python'.split()
    return all(m[k]==base[k] for k in keys) and fixed(m)==fixed(base) and bool(fixed(base))

def verify(folder, ids, fp, base):
    d=load(folder/'ok.json')
    check(d['train']==ids and d['fingerprint']==fp and d['summary']['options']==base['options']
          and d['sha']==sha(folder/'mesh.glb'), 'Cache mismatch: '+str(folder))
    validate(d,len(ids))
    return d

def lookup(ids,base,fp):
    for folder in sorted(b.OUT.glob('B%d-*'%len(ids))):
        job=folder/('job-'+digest(ids)[:16])
        if not (job/'ok.json').is_file(): continue
        m=read_plan(folder)
        if ids in m['paths'].values() and same(m,base):
            return job,verify(job,ids,digest(m),base)
    job=OUT/'jobs'/fp/digest(ids)
    if (job/'ok.json').exists():
        return job,verify(job,ids,fp,base)
    return job,None

def prepare(a):
    sys.path.insert(0,str(ROOT/'src'))
    from fa_monbv.algorithms.robust import Robust
    from fa_monbv.evaluation.poc02 import design
    base=read_plan(b.OUT/ANCHOR)
    p=Robust(base['angles'])
    plan=design(p,POOL,matched=a.matched)
    check(all(plan[k]==base['paths'][k] for k in ('mad','mix')), 'B12 mismatch')
    with CSV.open(encoding='utf-8-sig',newline='') as f:
        rows=[r for r in csv.DictReader(f) if r['domain']=='pizza' and r['cap']=='12']
    check(len(rows)==6, 'Expected six NBV-06 B12 records')
    seen=set()
    for r in rows:
        check(r['epsilon'] in ('','0.05'), 'Unexpected stopping condition')
        key=r['policy']+('_stop' if r['epsilon'] else '')
        check(key not in seen and list(map(int,r['ids'].split()))==plan[key]
              and int(r['attempts'])==len(plan[key]),'NBV-06 path mismatch: '+key)
        seen.add(key)
    allpaths={**base['paths'],**plan}
    for key,x in allpaths.items():
        check(x[0]==0 and len(set(x))==len(x) and 1<=len(x)<=12 and set(x)<=set(POOL),'Invalid train IDs')
    return base,p,allpaths

def worker(a):
    import numpy as np,cv2
    from ai import outline_hull as oh, textured_ar
    cv2.setNumThreads(2)
    base=read_plan(b.OUT/ANCHOR)
    fp=digest([digest(base),sha(HERE)])
    req=load(Path(a.worker))
    check(req['engine_key']==fp,'Changed input or worker')
    src=Path(a.source).resolve()
    d=Path(base['run'])
    images=d/'input'
    m=src/'colour'
    sparse=d/'outline-hull-v2/output/work/sparse/0'
    img=sorted(images.glob('*.jpg'))
    check(len(img)==90 and sparse.is_dir(),'Capture unavailable')
    files=img+[m/(x.name+'.png') for x in img]+[x for x in sparse.rglob('*') if x.is_file()]
    files += [Path(oh.__file__),Path(oh.surface.__file__),Path(textured_ar.__file__)]
    old={Path(k).resolve():v for k,v in base['hashes'].items()}
    for x in files:
        check(x.resolve() in old and sha(x)==old[x.resolve()],'Source changed: '+str(x))
    check(all(x.is_file() for x in old if sparse.resolve() in x.parents),'Missing sparse input')
    check(base['numpy_engine']==np.__version__ and base['cv']==cv2.__version__ and
          base['engine_python']==sys.version,'Engine environment changed')
    v,o,c=oh.load(images,m,sparse)
    names=[x.name for x in v]
    check(names==base['frames'] and len(o)==90,'Frame alignment mismatch')
    A=oh.surface.frame(oh.table_up(v,c,0)[0])
    r=(np.array([x.centre for x in v])-np.median(c['food'],axis=0))@A.T
    az=np.degrees(np.arctan2(r[:,2],r[:,0]))%360
    el=np.degrees(np.arcsin(r[:,1]/np.linalg.norm(r,axis=1)))
    np.testing.assert_allclose(np.column_stack([az[POOL],el[POOL]]),base['angles'],atol=1e-8,rtol=0)
    opt=oh.Options(voxels=112,texture_size=1024,faces=18000,misses=1)
    expected=[names[i] for i in TEST]
    def score(views,outlines,verts,faces,uvs,texture):
        check(len(views)==len(outlines)==9,'Wrong evaluation count')
        row={}
        for view,food in zip(views,outlines):
            im,draw=oh.surface.render_view(view,verts,faces,uvs,texture)
            draw=draw.astype(bool);food=np.asarray(food,bool)
            both=draw&food
            check(both.any(),'Empty intersection, undefined PSNR')
            row[view.name]=[float(both.sum()/(draw|food).sum()),float(oh.surface.psnr(view.image,im,both)),float(both.sum()/food.sum())]
        check(set(row)==set(expected),'Wrong evaluation IDs')
        vals=[row[k] for k in expected]
        return dict(rows=vals,median=np.median(vals,axis=0).tolist())
    def preview(mesh):
        p=mesh['positions'];p=p-(p.min(0)+p.max(0))/2;p=p/np.linalg.norm(p,axis=1).max()
        tiles=[]
        for yaw,pitch in [(0,80),(60,25),(160,8),(280,10)]:
            a1,b1=np.radians([yaw,pitch]);right=np.array([-np.sin(a1),0,np.cos(a1)])
            w=-np.array([np.cos(a1)*np.cos(b1),np.sin(b1),np.sin(a1)*np.cos(b1)])
            cam=oh.surface.View('',np.zeros((240,270,3),np.uint8),np.array([[370.,0,135],[0,370.,120],[0,0,1]]),np.array([right,np.cross(w,right),w]),np.array([0.,0.,3.9]))
            im,mask=oh.surface.render_view(cam,p,mesh['faces'],mesh['uvs'],mesh['texture'])
            im[mask==0]=35;tiles.append(im)
        return np.hstack(tiles)[:,:,::-1]
    previous=oh.score
    try:
        oh.score=score
        for seq,ids in enumerate(req['missing'],1):
            check(ids in req['paths'].values() and ids[0]==0 and len(ids)==len(set(ids))
                  and set(ids)<=set(POOL),'Invalid job')
            folder,saved=lookup(ids,base,fp)
            if saved:continue
            folder.mkdir(exist_ok=True,parents=True)
            print('Build',seq,'/',len(req['missing']),ids,flush=True)
            idx=ids+TEST
            summary,mesh=oh.build([v[i] for i in idx],[o[i] for i in idx],c,opt,expected.copy())
            check(mesh is not None and summary['options']==base['options'],'Reconstruction failed or options changed')
            jpg=cv2.imencode('.jpg',mesh['texture'][:,:,::-1])[1].tobytes()
            blob=textured_ar.glb(mesh['positions'],mesh['faces'],mesh['uvs'],jpg)
            result=dict(train=ids,test=TEST,summary=summary,sha=hashlib.sha256(blob).hexdigest(),fingerprint=fp)
            validate(result,len(ids))
            write(folder/'mesh.glb',blob)
            try:write(folder/'preview.jpg',cv2.imencode('.jpg',preview(mesh))[1].tobytes())
            except Exception as ex:print('No preview',repr(ex))
            save(folder/'ok.json',result)
    finally:
        oh.score=previous

def asset(folder):
    def enc(buf):return base64.b64encode(buf).decode()
    ret={}
    jpg=folder/'preview.jpg'
    if jpg.exists():ret['jpg']=enc(jpg.read_bytes())
    try:
        import trimesh, numpy as np
        g=trimesh.load(str(folder/'mesh.glb'),force='mesh',process=False)
        v=np.asarray(g.vertices,float)
        v=v-(v.max(0)+v.min(0))/2
        v=v/np.linalg.norm(v,axis=1).max()
        uv=g.visual.uv
        mat=g.visual.material
        tex=getattr(mat,'baseColorTexture',None)
        if tex is None:tex=mat.image
        image=io.BytesIO()
        tex.convert('RGB').save(image,format='JPEG',quality=92)
        ret.update(vertices=enc(np.column_stack([v,uv]).astype('<f4').tobytes()),
                   indices=enc(np.asarray(g.faces,dtype='<u4').tobytes()),tex=enc(image.getvalue()))
    except Exception as e:print('Preview fallback:',str(e)[:100])
    return ret

def report(out,base,p,paths,fp):
    from fa_monbv.evaluation.poc02 import assess,pareto
    rows=[];assets={};missing=[];view=[]
    for label,ids in paths.items():
        job,d=lookup(ids,base,fp)
        if d is None:
            if ids not in missing:missing.append(ids)
            continue
        vals=validate(d,len(ids))
        ix=[POOL.index(j) for j in ids]
        motion=sum(p.dist[i,j] for i,j in zip(ix,ix[1:]))
        t=assess(vals,motion,len(ids))
        psnr=statistics.median(x[1] for x in d['summary']['held_out']['rows'])
        key=digest(ids)
        if key not in assets:assets[key]=asset(job)
        rows.append(dict(label=label,**t,median_psnr=psnr,path_id=key,ids=' '.join(map(str,ids)),
                         glb=os.path.relpath(job/'mesh.glb',out).replace(chr(92),'/')))
        for j,x in zip(TEST,vals):view.append(dict(label=label,frame=j,iou_pct=x))
    check(rows,'No verified results available')
    for r,flag in zip(rows,pareto(rows)):r['pareto']=flag
    by={r['label']:r for r in rows}
    pairs=[]
    for k in ('mad','mix','switch'):
        if k in by and k+'_stop' in by:
            x,y=by[k],by[k+'_stop']
            pairs.append(dict(method=k,saved=x['n']-y['n'],mean_delta_pp=y['mean']-x['mean'],
                worst_delta_pp=y['worst']-x['worst'],weak3_delta_pp=y['weak3']-x['weak3'],
                saved_deg=x['degrees']-y['degrees']))
    for name,items in [('summary',rows),('per_view',view),('paired',pairs)]:
        if not items:continue
        with (out/(name+'.csv')).open('x',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(items[0]))
            w.writeheader();w.writerows(items)
    absent=[k for k in paths if k not in by]
    payload=dump(dict(rows=rows,assets=assets,missing=absent,view=view)).replace('<',r'\u003c')
    write(out/'scene.html',PAGE.replace('__DATA__',payload))
    save(out/'status.json',dict(missing=absent,unique_missing=len(missing),unique_measured=len(assets)))
    print('Measured paths:',len(assets),'| missing jobs:',len(missing),'| pending:',absent)
    for r in pairs:print(r)
    print(out/'scene.html')
    return missing

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build',action='store_true')
    parser.add_argument('--matched',action='store_true')
    parser.add_argument('--source',default=str(b.REPO/'.local/pizza-replay-7153'))
    parser.add_argument('--engine-python')
    parser.add_argument('--ai-parent')
    parser.add_argument('--worker',help=argparse.SUPPRESS)
    a=parser.parse_args()
    if a.worker:
        worker(a);return
    base,p,paths=prepare(a)
    fp=digest([digest(base),sha(HERE)])
    missing=[]
    for ids in paths.values():
        if ids not in missing and lookup(ids,base,fp)[1] is None:missing.append(ids)
    for ids in missing:print('Missing:',[k for k,x in paths.items() if x==ids],ids)
    if len(missing)>(8 if a.matched else 3):
        raise ValueError('Unexpected extra jobs. Review NBV-05.2 cache. No builds started.')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
    out=OUT/'runs'/stamp
    out.mkdir(parents=True)
    files=[HERE,Path(b.__file__),CSV,*sorted((ROOT/'src/fa_monbv').rglob('*.py'))]
    git=subprocess.run(['git','rev-parse','HEAD'],cwd=ROOT,capture_output=True,text=True)
    save(out/'manifest.json',dict(stage='PoC-02',evidence='offline pizza, shared geometry, one dish',
        git_base=git.stdout.strip(),cap=12,epsilon=.05,matched=a.matched,build=a.build,
        paths=paths,engine_key=fp,anchor=ANCHOR,missing=missing,tests=TEST,
        hashes={str(x.relative_to(ROOT)):sha(x) for x in files}))
    rc=0
    if missing and a.build:
        exe,env,mod=b.discover(a)
        rc=subprocess.call([exe,'-B','-u',str(HERE),'--source',str(Path(a.source).resolve()),
             '--worker',str(out/'manifest.json')],cwd=mod,env=env)
    pending=report(out,base,p,paths,fp)
    if rc or (a.build and pending):raise SystemExit('Incomplete. Verified jobs retained. Rerun to resume.')

PAGE=r'''<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FA-MONBV / PoC-02</title><style>
*{box-sizing:border-box}body{margin:0;background:#f1f5f2;color:#18363c;font:16px/1.55 Arial,Tahoma,sans-serif}main{width:min(1200px,95%);margin:24px auto}h1,h2,p{margin:0}h1{font-size:clamp(23px,3vw,36px)}h2{font-size:19px}b{color:#00695e}p,small{color:#536b6e}code,strong{font-family:Consolas,monospace}
header,.bar{display:flex;gap:10px;align-items:center;justify-content:space-between;flex-wrap:wrap}
section,article{background:white;padding:15px;margin-top:14px;border-radius:15px;border:1px solid #d7e2de;min-width:0}
button,select{font:inherit;background:white;color:#154e50;border:1px solid #b5cdc7;cursor:pointer;padding:7px 12px;border-radius:8px}button:hover{background:#e9f7f0}select{font-family:monospace;font-weight:bold;max-width:100%}
.two{display:grid;grid-template-columns:1fr 1fr;gap:14px}.stage{background:radial-gradient(ellipse at 50% 50%,#275158,#10282e);border-radius:12px;margin:12px 0;display:grid;place-items:center;overflow:hidden;min-height:130px}
canvas{width:100%;height:clamp(210px,28vw,320px);touch-action:none;cursor:grab}.stage img{max-width:100%}
.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:5px}.metrics div{background:#f0f6f4;border-radius:8px;padding:7px}.metrics strong{display:block;font-size:clamp(14px,1.55vw,21px);direction:ltr;text-align:right}
.metrics div:nth-child(3){background:#025f58;color:white}.metrics div:nth-child(3) small{color:#cff8e4}article code{font-size:13px;display:block;overflow-wrap:anywhere;margin-top:8px}
#delta{background:#123940;color:white;display:flex;flex-wrap:wrap;justify-content:space-around;gap:10px}#delta strong{color:#93efce;display:inline-block;margin-right:6px}
.scroll{overflow:auto}table{border-collapse:collapse;width:100%;text-align:center;white-space:nowrap}th,td{padding:7px 12px;border-bottom:1px solid #e1ebe7;font-variant-numeric:tabular-nums}th{background:#f4f8f6}td:first-child{text-align:left;font:15px monospace}td a{color:#00695e}tr.on{background:#e3f5ed}#pending{color:#8a4e15;overflow-wrap:anywhere}
@media(max-width:760px){.two{grid-template-columns:1fr;gap:0}article,section{padding:10px}.metrics strong{font-size:15px}}
</style><main>
<header><div><b>FA-MONBV / PoC-02</b><h1>كم صورة نحتاج لإعادة بناء البيتزا؟</h1></div><div><b id="cnt"></b><p>طبق واحد · ٩ صور تقييم · معايرة مشتركة</p></div></header>
<section class="bar"><div><b>مقارنة مسارين محفوظين</b><p>اسحب لتدوير المجسمين معًا. استخدم العجلة للتقريب.</p></div><button id="reset">إعادة المنظور</button><button id="swap">تبديل المقارنة</button></section>
<div class="two" id="duo"></div><section id="delta"></section>
<section><h2>تطابق الحدود في كل صورة تقييم (%)</h2><div class="scroll" id="angles"></div></section>
<section><div class="bar"><h2>المسارات المقاسة</h2><label><input id="filter" type="checkbox"> عرض جبهة باريتو فقط</label></div><p>نفضّل متوسطًا أعلى لتطابق الحدود ولأضعف ثلاث زوايا، مع صور أقل وحركة زاوية أقل. الحركة محسوبة بين اتجاهات الصور المختارة.</p>
<div class="scroll"><table><thead><tr><th>المسار</th><th>الصور</th><th>المتوسط %</th><th>الأضعف %</th><th>أضعف ثلاث %</th><th>الحركة °</th><th>PSNR dB</th><th>باريتو</th><th>المجسم</th></tr></thead><tbody id="all"></tbody></table></div>
<p id="pending"></p></section><section><b>كيف تقرأ النتيجة؟</b><p>كل مسار ينتهي بـ stop يستخدم عتبة 0.05 مع سقف 12 محاولة. يشير first إلى بداية مسار السقف نفسه. قد تشير تسميات مختلفة إلى الصور ذاتها. درجات التقييم خاصة بهذا الطبق ولا تقيس دقة السطح مقابل مرجع مستقل. هذه إعادة تشغيل محلية محفوظة.</p></section></main>
<script>
const D=__DATA__, $=id=>document.getElementById(id), rows=D.rows, f=x=>x.toFixed(2);
let yaw,pitch,zoom;const draw=[];
function reset(){yaw=0;pitch=.72;zoom=1;render()}
function render(){draw.forEach(fn=>fn())}
function decode(data,Type){return new Type(Uint8Array.from(atob(data),c=>c.charCodeAt(0)).buffer)}
function viewer(box,k){
 const canvas=document.createElement('canvas'),gl=canvas.getContext('webgl2',{alpha:true,antialias:true});
 let serial=0,prog,tex,buf,idx,loc;
 function fallback(a){box.innerHTML=a.jpg?'<img src="data:image/jpeg;base64,'+a.jpg+'">':'<span style="color:white">افتح ملف GLB من الجدول</span>';draw[k]=()=>{}}
 if(!gl)return fallback;
 function shader(type,s){let r=gl.createShader(type);gl.shaderSource(r,s);gl.compileShader(r);if(!gl.getShaderParameter(r,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(r));gl.attachShader(prog,r)}
 prog=gl.createProgram();
 try{shader(gl.VERTEX_SHADER,`#version 300 es
 layout(location=0) in vec3 p;layout(location=1) in vec2 uv;out vec2 t;uniform vec4 rot;
 void main(){float a=rot.x,b=rot.y;vec3 q=vec3(cos(a)*p.x+sin(a)*p.z,p.y,-sin(a)*p.x+cos(a)*p.z);
 vec3 r=vec3(q.x,cos(b)*q.y-sin(b)*q.z,sin(b)*q.y+cos(b)*q.z);
 gl_Position=vec4(r.x*rot.z,r.y*rot.w,-r.z*.45,1.);t=vec2(uv.x,1.-uv.y);}`);
 shader(gl.FRAGMENT_SHADER,`#version 300 es
 precision mediump float;in vec2 t;uniform sampler2D im;out vec4 col;void main(){col=texture(im,t);}`);
 gl.linkProgram(prog);if(!gl.getProgramParameter(prog,gl.LINK_STATUS))return fallback}catch(e){return fallback}
 gl.useProgram(prog);gl.enable(gl.DEPTH_TEST);buf=gl.createBuffer();idx=gl.createBuffer();tex=gl.createTexture();loc=gl.getUniformLocation(prog,'rot');
 let down=null;
 canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);down=[e.clientX,e.clientY,yaw,pitch]};
 canvas.onpointermove=e=>{if(down){yaw=down[2]+.012*(e.clientX-down[0]);pitch=down[3]+.012*(e.clientY-down[1]);render()}};
 canvas.onlostpointercapture=canvas.onpointerup=()=>down=null;
 canvas.onwheel=e=>{e.preventDefault();zoom=Math.min(3,Math.max(.4,zoom*Math.exp(-e.deltaY*.001)));render()};
 return a=>{
 let id=++serial;if(!a.vertices)return fallback(a);
 box.replaceChildren(canvas);draw[k]=()=>{};gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
 let img=new Image();img.onerror=()=>{if(id===serial)fallback(a)};img.onload=()=>{
 if(id!==serial)return;
 gl.bindBuffer(gl.ARRAY_BUFFER,buf);gl.bufferData(gl.ARRAY_BUFFER,decode(a.vertices,Float32Array),gl.STATIC_DRAW);
 for(let j=0;j<2;j++){gl.enableVertexAttribArray(j);gl.vertexAttribPointer(j,3-j,gl.FLOAT,false,20,j*12)}
 let ii=decode(a.indices,Uint32Array);gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,idx);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,ii,gl.STATIC_DRAW);
 gl.bindTexture(gl.TEXTURE_2D,tex);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,img);gl.generateMipmap(gl.TEXTURE_2D);
 draw[k]=()=>{let w=canvas.width=canvas.clientWidth*2,h=canvas.height=canvas.clientHeight*2;
 gl.viewport(0,0,w,h);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.uniform4f(loc,yaw,pitch,zoom*.94*h/w,zoom*.94);gl.drawElements(gl.TRIANGLES,ii.length,gl.UNSIGNED_INT,0)};
 draw[k]()};img.src='data:image/jpeg;base64,'+a.tex
 }}
const panes=[0,1].map(i=>{let el=document.createElement('article');$('duo').append(el);
 el.innerHTML='<div class="bar"><b>'+(i?'ب · المقارنة':'أ · المرجع')+'</b><select dir="ltr"></select></div><div class="stage"></div><div class="metrics"></div><code dir="ltr"></code>';
 let s=el.querySelector('select'),show=viewer(el.querySelector('.stage'),i);
 rows.forEach(r=>s.add(new Option(r.label+' / '+r.n,r.label)));s.value=i?'mix_stop':'mix';if(!s.value)s.selectedIndex=0;s.onchange=update;
 return {s,el,show}});
function table(){
 $('all').innerHTML=rows.filter(r=>!$('filter').checked||r.pareto).sort((a,b)=>b.weak3-a.weak3).map(r=>'<tr class="'+(panes.some(p=>p.s.value===r.label)?'on':'')+'"><td dir="ltr">'+r.label+'</td><td>'+r.n+'</td>'+[r.mean,r.worst,r.weak3,r.degrees,r.median_psnr].map(v=>'<td>'+f(v)+'</td>').join('')+'<td>'+(r.pareto?'✓':'—')+'</td><td><a href="'+r.glb+'">GLB</a></td></tr>').join('')
}
function update(){
 const [a,b]=panes.map(({s,el,show})=>{let r=rows.find(t=>t.label===s.value);show(D.assets[r.path_id]);
 el.querySelector('code').textContent=r.ids.split(' ').join(' → ');
 el.querySelector('.metrics').innerHTML=[['الصور',r.n],['متوسط IoU',f(r.mean)+'%'],['أضعف ثلاث',f(r.weak3)+'%'],['الحركة',Math.round(r.degrees)+'°']].map(([k,v])=>'<div><small>'+k+'</small><strong>'+v+'</strong></div>').join('');return r});
 $('delta').innerHTML='<b style="color:white">الفرق (ب − أ)</b>'+[['الصور',b.n-a.n,''],['المتوسط',b.mean-a.mean,' pp'],['أضعف ثلاث',b.weak3-a.weak3,' pp'],['الحركة',b.degrees-a.degrees,'°']].map(([k,v,u])=>'<span>'+k+'<strong dir="ltr">'+(v>0?'+':'')+f(v)+u+'</strong></span>').join('');
 let tab=[a,b].map(r=>D.view.filter(x=>x.label===r.label));
 $('angles').innerHTML='<table><tr><th>الصورة</th>'+tab[0].map(x=>'<th>'+x.frame+'</th>').join('')+'</tr>'+tab.map((t,i)=>'<tr><td>'+t[0].label+'</td>'+t.map((v,j)=>'<td style="background:'+(v.iou_pct>tab[1-i][j].iou_pct?'#def5ea':'white')+'">'+f(v.iou_pct)+'</td>').join('')+'</tr>').join('')+'</table>';
 table()
}
$('cnt').textContent=Object.keys(D.assets).length+' مسارًا فريدًا · '+rows.length+' إعدادًا مقاسًا';
$('pending').textContent=D.missing.length?'مسارات تنتظر القياس — '+D.missing.join(' / '):'';
$('swap').onclick=()=>{let [a,b]=panes.map(p=>p.s);[a.value,b.value]=[b.value,a.value];update()};
$('reset').onclick=reset;$('filter').onchange=table;window.onresize=render;reset();update();
</script></html>'''
if __name__=='__main__':main()
