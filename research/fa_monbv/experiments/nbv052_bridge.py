"""Local E06 pilot. Never imports/executes the archived scripts.
Default = report and plan only. --build runs the existing engine in a separate interpreter.
Archive and release outputs are always separate. Holdout shares geometry with training.
"""
from pathlib import Path
import json, sys, os, argparse, math, csv, statistics as st, subprocess as sp
import hashlib, time, base64

HERE=Path(__file__).resolve()
LAB=HERE.parents[1]
REPO=LAB.parents[1]
OUT=LAB/'results'/'nbv052'/'pizza'
OLD='support uniform mad shape random0 random1 random2'.split()
TEST=list(range(5,90,10))
POOL=[i for i in range(90) if i not in TEST]
def load(f): return json.loads(f.read_text(encoding='utf-8-sig'))
def dump(x): return json.dumps(x,ensure_ascii=True,allow_nan=False,sort_keys=True)
def sha(p):
    with p.open('rb') as f:
        h=hashlib.sha256()
        for part in iter(lambda:f.read(1048576),b''): h.update(part)
        return h.hexdigest()
def write(p,data):
    tmp=p.with_name(p.name+'.'+str(os.getpid())+'.tmp')
    tmp.write_bytes(data if isinstance(data,bytes) else data.encode('utf8'))
    tmp.replace(p)
def save(p,x):write(p,dump(x))
def check(ok,msg):
    if not ok: raise ValueError(msg)
def validate(d,n):
    t=d['train'];s=d['summary']
    check(d['test']==TEST and t[0]==0 and len(t)==len(set(t))==n and set(t)<=set(POOL),'split or budget mismatch')
    check(s['version']=='outline-hull-v1' and s['status']=='succeeded' and s['photos_used']==n and s['photos_held_out']==9,'unexpected engine status or counts')
    r=s['held_out']['rows']
    check(len(r)==9 and all(len(z)==3 and all(map(math.isfinite,z)) and 0<=z[0]<=1 and 0<=z[2]<=1 for z in r),'invalid scores')
    return [100*z[0] for z in r]
def report(folder,records,label,n,previews=None):
    folder.mkdir(exist_ok=True,parents=True)
    data={}; rows=[]
    for key,d in records.items():
        x=validate(d,n);s=d['summary']
        a=[st.mean(x),st.median(x),min(x),st.mean(sorted(x)[:3]),st.median(z[1] for z in s['held_out']['rows'])]
        depth=(s.get('point_depth') or {}).get('median_share_of_width')
        a+=[100*depth if depth is not None else None]
        rows.append([key]+a)
        data[key]=dict(scores=x,ids=d['train'],a=a)
        if previews and key in previews:
            pic=previews[key]/'preview.jpg'
            if pic.exists():data[key]['pic']=base64.b64encode(pic.read_bytes()).decode()
            data[key]['file']=(previews[key].relative_to(folder)/'mesh.glb').as_posix()
    if not rows:return
    plan=folder/'plan.json'
    if plan.exists():
        meta=load(plan)
        coords=dict(zip(meta['pool'],meta['angles']))
        def unit(pair):
            az,el=map(math.radians,pair)
            return math.cos(az)*math.cos(el), math.sin(az)*math.cos(el), math.sin(el)
        for row in rows:
            pts=[unit(coords[i]) for i in data[row[0]]['ids']]
            path=sum(math.degrees(math.acos(max(-1,min(1,sum(x*y for x,y in zip(a,b)))))) for a,b in zip(pts,pts[1:]))
            row.append(path)
        for r in rows:
            good=not any(z[4]>=r[4] and z[7]<=r[7] and (z[4]>r[4] or z[7]<r[7]) for z in rows)
            r.append(int(good))
            data[r[0]]['a']+=r[7:]

    import io
    f=io.StringIO()
    w=csv.writer(f);w.writerow('method mean_iou_pct median_iou_pct worst_pct weak3_pct median_psnr_db depth_pct'.split()+(['motion_deg','pareto_weak3_motion'] if plan.exists() else []));w.writerows(rows)
    write(folder/'summary.csv',f.getvalue())
    print(label,flush=True);print(f.getvalue().strip(),flush=True)
    write(folder/'comparison.html',PAGE.replace('%%LABEL%%',label).replace('%%DATA%%',dump(data).replace('<',r'\u003c')))
def archive(src):
    rec={k:load(src/(k+'.json')) for k in OLD}
    for k,d in rec.items():
        validate(d,12)
        check(d['summary']['options']==rec['support']['summary']['options'],'Different historical options '+k)
    h=hashlib.sha256(dump(rec).encode()).hexdigest()[:12]
    out=OUT/('archive-'+h)
    report(out,rec,'Historical replay / shared geometry',12)
    print('Archived scores:',out/'comparison.html',flush=True)
    return rec
def discover(a):
    roots=[REPO,REPO.with_name('MenuAR-AI-Product')]
    if a.ai_parent:
        modules=[Path(a.ai_parent).resolve()]
    else:
        modules=[]
        for base in roots:
            if not base.is_dir():continue
            for depth in range(5):
                for pat in ['ai/outline_hull.py','ai/outline_hull/__init__.py']:
                    for q in base.glob('*/'*depth+pat):
                        if any(z.startswith('.') or z in ('node_modules','venv') for z in q.relative_to(base).parts):continue
                        modules.append(q.parents[1 if q.name!='__init__.py' else 2])
    print('Engine locations:',[str(z) for z in modules],flush=True)
    for module in dict.fromkeys(modules):
        if a.engine_python:
            exes=[Path(a.engine_python)]
        else:
            exes=[r/'.venv'/'Scripts'/'python.exe' for r in [module,module.parent,*roots]]
            exes += [Path(sys.executable)]
        for e in dict.fromkeys(exes):
            if not e.is_file():continue
            env=os.environ.copy()
            env['PYTHONPATH']=os.pathsep.join(map(str,[module,REPO]))
            env['PYTHONDONTWRITEBYTECODE']='1'
            z=sp.run([str(e),'-c','import cv2,numpy; from ai import outline_hull,textured_ar;print(outline_hull.__file__)'],env=env,cwd=module,capture_output=True,text=True)
            if not z.returncode:
                print('Engine:',e,z.stdout.strip(),flush=True)
                return str(e),env,module
            print('Unavailable:',e,z.stderr.strip().splitlines()[-1:] ,flush=True)
    raise RuntimeError('Pass --engine-python PATH_TO_PYTHON --ai-parent DIRECTORY_CONTAINING_ai')
def worker(a,src):
    import numpy as np,cv2
    from ai import outline_hull as oh, textured_ar
    cv2.setNumThreads(2)
    rec={k:load(src/(k+'.json')) for k in OLD}
    ref=rec['support']['summary']['options']
    roots=[Path(a.run).resolve()] if a.run else [d for d in (REPO/'.local/phone-live-5198/runs').glob('715*') if (d/'input').is_dir() and (d/'outline-hull-v2/output/work/sparse/0').is_dir()]
    check(len(roots)==1,'Expected one 715* capture. Supply --run FULL_RUN_DIRECTORY')
    d=roots[0];m=src/'colour';images=d/'input';sparse=d/'outline-hull-v2/output/work/sparse/0'
    img=sorted(images.glob('*.jpg'))
    check(len(img)==90 and all((m/(p.name+'.png')).is_file() for p in img),'Expected 90 JPG with colour/<filename>.png')
    v,o,c=oh.load(images,m,sparse)
    names=[x.name for x in v]
    check(len(v)==len(o)==len(set(names))==90,'Invalid frame alignment')
    A=oh.surface.frame(oh.table_up(v,c,0)[0])
    r=(np.array([x.centre for x in v])-np.median(c['food'],axis=0))@A.T
    az=np.degrees(np.arctan2(r[:,2],r[:,0]))%360
    el=np.degrees(np.arcsin(r[:,1]/np.linalg.norm(r,axis=1)))
    coords=np.column_stack([az[POOL],el[POOL]]).tolist()
    print('Elevation range:',min(el[POOL]),max(el[POOL]),flush=True)
    env=os.environ.copy();env['PYTHONPATH']=str(LAB/'src')
    cmd='import json,sys,numpy; from pizza_protocol import select; a=json.load(sys.stdin); print(json.dumps([select(a,12),select(a,int(sys.argv[1])),numpy.__version__]))'
    z=sp.run([a.lab_python,'-c',cmd,str(a.budget)],input=dump(coords),cwd=HERE.parent,env=env,text=True,stdout=sp.PIPE,check=True)
    reference,plans,npv=json.loads(z.stdout)
    bad=[k for k in OLD if rec[k]['test']!=TEST or rec[k]['train']!=reference[k]]
    print('Historical paths matched:',7-len(bad),'/ 7',flush=True)
    for key in bad:print(key,'saved',rec[key]['train'],'computed',reference[key],flush=True)
    check(not bad,'Historical replay mismatch. No builds started.')
    files=img+[m/(p.name+'.png') for p in img]+[p for p in sparse.rglob('*') if p.is_file()]
    source=[HERE,HERE.with_name('pizza_protocol.py'),Path(oh.__file__),Path(oh.surface.__file__),Path(textured_ar.__file__)]
    source+=list((LAB/'src/fa_monbv').rglob('*.py'))
    hashes={str(q):sha(q) for q in files+source}
    runs={}
    for key,ids in plans.items():
        check(len(set(ids))==len(ids)==a.budget and set(ids)<=set(POOL) and ids[0]==0,'Unsafe split')
        runs.setdefault(tuple(ids),[]).append(key)
    meta=dict(stage='NBV-05.2',evidence='single pizza, offline, shared geometry',run=str(d),hashes=hashes,
        frames=names,tests=TEST,pool=POOL,angles=coords,options=ref,paths=plans,budget=a.budget,
        h=.2,motion=.3,seeds=[42,43,44],numpy_lab=npv,numpy_engine=np.__version__,cv=cv2.__version__,
        engine_python=sys.version,lab_python=a.lab_python)
    fingerprint=hashlib.sha256(dump(meta).encode()).hexdigest()
    out=OUT/('B'+str(a.budget)+'-'+fingerprint[:16])
    out.mkdir(parents=True,exist_ok=True)
    save(out/'plan.json',meta)
    print('Plan:',out,flush=True)
    for ids,methods in runs.items():print(','.join(methods),list(ids),flush=True)
    print('Unique ordered jobs:',len(runs),flush=True)
    if not a.build:return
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
    completed={};links={};errors={}
    try:
        oh.score=score
        for seq,(ids,keys) in enumerate(runs.items(),1):
            folder=out/('job-'+hashlib.sha256(dump(ids).encode()).hexdigest()[:16])
            folder.mkdir(exist_ok=True)
            file=folder/'ok.json';glb=folder/'mesh.glb'
            print(seq,'/',len(runs),keys,flush=True)
            try:
                saved=load(file) if file.exists() else None
                if saved and saved['train']==list(ids) and saved['fingerprint']==fingerprint and glb.exists() and saved['sha']==sha(glb):
                    validate(saved,a.budget)
                    print('resumed',flush=True)
                else:
                    t=time.perf_counter();idx=list(ids)+TEST
                    summary,mesh=oh.build([v[i] for i in idx],[o[i] for i in idx],c,opt,expected.copy())
                    save(folder/'engine.json',summary)
                    check(mesh is not None and summary.get('status')=='succeeded',summary.get('reason','build failed'))
                    check(summary['options']==ref,'Engine settings changed')
                    jpg=cv2.imencode('.jpg',mesh['texture'][:,:,::-1])[1].tobytes()
                    blob=textured_ar.glb(mesh['positions'],mesh['faces'],mesh['uvs'],jpg)
                    saved=dict(train=list(ids),test=TEST,summary=summary,seconds=time.perf_counter()-t,fingerprint=fingerprint,sha=hashlib.sha256(blob).hexdigest())
                    validate(saved,a.budget)
                    write(glb,blob)
                    try:write(folder/'preview.jpg',cv2.imencode('.jpg',preview(mesh))[1].tobytes())
                    except Exception as ex:print('Preview unavailable',repr(ex))
                    save(file,saved)
                for key in keys:completed[key]=saved;links[key]=folder
            except Exception as ex:
                errors[keys[0]]=repr(ex)
                print('FAILED',repr(ex),flush=True)
                save(folder/'failure-'+str(time.time_ns())+'.json',dict(methods=keys,error=repr(ex)))
                if not completed:break
    finally:
        oh.score=previous
        report(out,completed,'E06 / B='+str(a.budget)+' / shared geometry',a.budget,links)
        save(out/'progress.json',dict(done=list(completed),failed=errors,planned=list(plans)))
        print('Results:',out,flush=True)
    check(len(completed)==len(plans),'Incomplete. See progress.json and rerun same command to resume.')

PAGE='''<!DOCTYPE html><html lang="ar" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>FA-MONBV · بيتزا</title>
<style>
*{box-sizing:border-box}body{background:#edf2f0;color:#123634;font:15px/1.65 Tahoma,Arial;margin:0}main{max-width:1120px;margin:auto;padding:26px 18px}header,section{background:white;padding:18px 22px;border-radius:16px;margin:14px 0}header{background:#113935;color:white}h1,h2,p{margin:4px 0}h1{font-size:25px}h2{font-size:18px}header small{color:#91ddcc}small{color:#506961}strong{font-size:25px;color:#00655d;display:block;direction:ltr;text-align:right}select{font:inherit;padding:4px 14px;border:1px solid #9cb9b4;border-radius:7px;background:white;color:#124538}article{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}aside{background:#f1f6f4;padding:10px;border-radius:10px}table{border-collapse:collapse;width:100%;text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}td,th{padding:7px 10px;border-bottom:1px solid #e3ecea}td{direction:ltr}th{color:#47635c;font-size:13px}div{overflow-x:auto}img{width:100%;border-radius:8px}a{color:#006055}.a{color:#007561}.b{color:#ae4d19}.bars{background:#f2f4f3;min-width:148px;width:48%;direction:ltr}.bar{height:7px;border-radius:4px;background:#007561;margin:3px}.bar.b{background:#c7692f}.pair{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:12px}bdi{font-family:Consolas,monospace} @media(max-width:670px){main{padding:7px}section,header{padding:13px}article{grid-template-columns:1fr}strong{font-size:20px}td,th{padding:6px 5px}.bars{min-width:70px}}
</style><main>
<header><small><bdi>FA-MONBV / NBV-05.2</bdi> · %%LABEL%%</small><h1>أيّ مسار حسّن أضعف زوايا البيتزا؟</h1><p>تجربة واقعية على طبق واحد · ٩ صور تقييم · معايرة هندسية مشتركة · النتائج استكشافية</p></header>
<section><div class="pair"><b class="a">أ</b><select id="x"></select><b class="b">ب</b><select id="y"></select><small>الفروق بالنقاط المئوية لصالح أ عندما تكون موجبة</small></div><article id="cards"></article></section>
<section><h2>تطابق الحدود لكل صف تقييم</h2><small>ترتيب الصفوف كما في التقرير. المقارنة بين صفين تفترض ثبات ترتيب التقييم. تبدأ الأعمدة من صفر.</small><div id="bars"></div></section>
<section><h2>مقارنة المسارات</h2><small>IoU وعمق النقاط بالنسبة المئوية. PSNR بالديسيبل على تقاطع القناعين. العمق مقارنة بالسحابة المشتركة. باريتو عند توفره يقارن متوسط أضعف ٣ ومجموع الحركة الزاوية للنتائج المكتملة.</small><div id="stats"></div></section>
<section id="images"></section>
<footer>صور التقييم مستبعدة من مسارات التصوير. المعايرة المشتركة تحدّ من استقلال التقييم. لا تمثّل هذه المقارنة اختبار توجيه حي.</footer></main>
<script>
const D=%%DATA%%,$=s=>document.getElementById(s),keys=Object.keys(D),num=x=>x==null?'—':x.toFixed(2),diff=x=>(x>0?'+':'')+num(x);
function table(head,rows){return '<table><tr>'+head.map(v=>'<th>'+v+'</th>').join('')+'</tr>'+rows.map(r=>'<tr>'+r.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</table>'}
for(let k of ['x','y'])$(k).innerHTML=keys.map(v=>'<option>'+v+'</option>').join('');
$('x').value=keys.includes('support')?'support':keys[0];$('y').value=keys.includes('uniform')?'uniform':keys.at(-1);
$('stats').innerHTML=table(['الطريقة','المتوسط','الوسيط','الأسوأ','أضعف ٣','PSNR','العمق ↓',...(D[keys[0]].a.length>6?['المسار °','باريتو ١']:[])],keys.map(k=>[k,...D[k].a.map(num)]));
function show(){
let x=$('x').value,y=$('y').value,a=D[x],b=D[y];
$('cards').innerHTML=[[0,'فرق المتوسط'],[2,'فرق أضعف زاوية'],[3,'فرق متوسط أضعف ٣']].map(([i,t])=>'<aside>'+t+'<strong>'+diff(a.a[i]-b.a[i])+'</strong></aside>').join('');
$('bars').innerHTML=table(['الصف',x,y,'الفرق','IoU %'],a.scores.map((v,i)=>[i+1,num(v),num(b.scores[i]),diff(v-b.scores[i]),'<div class="bars"><div class="bar" style="width:'+v+'%"></div><div class="bar b" style="width:'+b.scores[i]+'%"></div></div>']));
$('images').innerHTML=[x,y].map(k=>'<h2><bdi>'+k+'</bdi></h2><p><bdi>'+D[k].ids.join(' → ')+'</bdi></p>'+(D[k].pic?'<img alt="'+k+'" src="data:image/jpeg;base64,'+D[k].pic+'">':'')+(D[k].file?'<a href="'+D[k].file+'">فتح ملف GLB المحلي</a>':'')).join('');
}
$('x').onchange=$('y').onchange=show;show()
</script></html>'''

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,default=REPO/'.local/pizza-replay-7153')
    parser.add_argument('--run')
    parser.add_argument('--budget',type=int,default=12,choices=[4,6,8,10,12,16,20])
    parser.add_argument('--engine-python')
    parser.add_argument('--ai-parent')
    parser.add_argument('--lab-python',default=None,help=argparse.SUPPRESS)
    g=parser.add_mutually_exclusive_group()
    g.add_argument('--report',action='store_true')
    g.add_argument('--build',action='store_true')
    args=parser.parse_args()
    src=args.source.resolve(strict=True)
    check(not OUT.resolve().is_relative_to(src),'Source and output overlap')
    if args.lab_python:
        worker(args,src)
        return
    archive(src)
    if args.report:return
    exe,env,mod=discover(args)
    cmd=[exe,'-B','-u',str(HERE),'--source',str(src),'--lab-python',sys.executable,'--budget',str(args.budget)]
    if args.run:cmd+=['--run',str(Path(args.run).resolve())]
    if args.build:cmd+=['--build']
    raise SystemExit(sp.call(cmd,cwd=mod,env=env))
if __name__=='__main__':main()
