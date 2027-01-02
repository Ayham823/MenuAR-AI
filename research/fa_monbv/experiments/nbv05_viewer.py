"""Local driver for NBV-05. Cached visibility, new decisions, offline replay."""
import sys, json, platform, subprocess, csv, hashlib, time
from pathlib import Path
import numpy as np
import poc01_viewer as old
from fa_monbv.algorithms import nbv05 as alg
from fa_monbv.evaluation import multiobjective as ev
from fa_monbv.mathematics import objectives as obj, pareto
from fa_monbv.geometry.views import candidates

L=[0,.05,.1,.2,.3,.5,.75,1]
P=alg.Policy(old.GRID)
PACK=old.ROOT/'workspace/assets/pancakes05.npz'
HASH='3241e9a5428f6fdbba4926888cc76d59fc82b289f26601b47c2d3a95472976ad'
def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def data():
    _,foods=old.read_pack('--rebuild' in sys.argv)
    b=foods['burger']
    i=b['scene'].face_ids
    b['parts']={k:b['omega']&(i>=lo)&(i<hi) for k,(lo,hi) in b['scene'].parts.items()}
    if digest(PACK)!=HASH:
        raise ValueError('Wrong pancakes05.npz')
    with np.load(PACK,allow_pickle=False) as z:
        scene=old.make_scene(z['source'].tobytes())
        m,w=z['masks'],z['weights']
        np.testing.assert_array_equal(old.v.sample_weights(scene.mesh,scene.face_ids),w)
        if '--rebuild' in sys.argv:
            np.testing.assert_array_equal(m,old.rebuild(scene))
        foods['pancakes']=dict(m=m,w=w,scene=scene)
    return foods

def timed():
    result={}
    for n in (33,128,512):
        p=alg.Policy(candidates(n))
        times=[]
        for i in range(55):
            t=time.perf_counter_ns()
            p.decide('V3',(0,1),beta=.2)
            times.append((time.perf_counter_ns()-t)/1e6)
        result[n]=[float(f(times[5:])) for f in (np.mean,np.median,lambda a:np.percentile(a,95))]
    return result

def check(r,key,l):
    for t,s in enumerate(r['steps'],2):
        x=obj.features(P,r['path'][:t])
        w=np.r_[(1-l)*np.array(alg.BASE[key]),l]
        ids=s['left']
        a=x[ids][:,w>0].round(12)
        # Numeric ties are allowed within the planner's 12-digit precision.
        pos=ids.index(s['j'])
        if not pareto.front(a)[pos]:
            delta=(a-a[pos])@w[w>0]
            if np.any((a>=a[pos]).all(1)&(delta>1e-10)):
                raise AssertionError('Dominated selection')

def stats(r):
    parts=r['parts']
    return [100*r['auc'],100*r['curve'][-1],r['total'],r['mean'],r['peak'],100*r['regret'],
            100*(parts['cheese'][1]-parts['cheese'][0]) if parts else 0,
            100*parts['cheese'][-1] if parts else 0,
            100*min(y[-1] for y in parts.values()) if parts else 0]
def main():
    foods=data()
    out=old.ROOT/'results'/'nbv05'/old.now()
    out.mkdir(parents=True)
    rows=[]; by={}
    for food,f in foods.items():
        rows0=len(rows)
        by[food]=[]
        with (out/(food+'.jsonl')).open('x',encoding='utf8') as file:
            for key in alg.BASE:
                if key=='V4' and food!='burger':continue
                for l in L:
                    sessions=[]
                    for i in range(8):
                        r=ev.evaluate(P,f,[8+i,8+(i+2)%8],key,l)
                        if food=='burger':check(r,key,l)
                        file.write(old.dump(dict(method=key,lam=l,start=i,**r))+'\n')
                        sessions.append({k:r[k] for k in ('curve','path','parts','total','auc')})
                    by[food].append(dict(key=key,l=l,r=sessions))
        with (out/(food+'.jsonl')).open(encoding='utf8') as file:
            it=iter(file)
            for item in by[food]:
                a=np.mean([stats(json.loads(next(it))) for _ in range(8)],axis=0)
                item['a']=a.tolist()
                if food!='burger':item['a'][6:]=[None]*3
                rows.append([food,item['key'],item['l'],*item['a']])
        flags=pareto.front([[it['a'][0],-it['a'][2]] for it in by[food]])
        for it,fl in zip(by[food],flags):
            it['front']=bool(fl)
        print(food,'settings',len(rows)-rows0,flush=True)
    with (out/'summary.csv').open('x',encoding='utf8',newline='') as f:
        c=csv.writer(f);c.writerow('food method lambda auc_pct c12_pct move_deg mean_deg peak_deg regret_pp cheese3_pp cheese12_pct min12_pct'.split());c.writerows(rows)
    def git(*args):
        try:return subprocess.check_output(['git',*args],cwd=old.ROOT,stderr=subprocess.DEVNULL,text=True).strip()
        except (OSError,subprocess.CalledProcessError):return None
    files=[Path(x.__file__) for x in (alg,obj,ev,pareto,old,old.sessions,old.v,old.ref,old.views,old.nbv04)]
    files.extend([Path(__file__),PACK,old.PACK,old.ROOT/'src/fa_monbv/mathematics/coverage.py'])
    meta=dict(stage='NBV-05',evidence='simulation',run=out.name,head=git('rev-parse','HEAD'),
              worktree=git('status','--short','--untracked-files=all','--','.'),weights=alg.BASE,lambdas=L,
              hashes={x.name:digest(x) for x in files},radius=1.5,grid=P.p.tolist(),hfov=70,seed=42,
              timing_mean_median_p95_ms=timed(),budget=12,starts=8,samples=4096,q=512,rebuild='--rebuild' in sys.argv,
              source='Kenney Food Kit CC0. Pancakes flattened as one mesh for extra simulation.',
              python=platform.python_version(),numpy=np.__version__,trimesh=old.tm.__version__,plotly=old.plotly.__version__)
    old.save(out/'manifest.json',meta)
    print(meta['timing_mean_median_p95_ms'])
    print(out)
    payload=dict(run=out.name,grid=P.p.tolist(),by=by,weights=alg.BASE,ls=L,
                 mesh={k:old.render_model(f) for k,f in foods.items()},xyz=[old.views.pose(*x,1.5)[0].tolist() for x in P.p])
    page=PAGE.replace('%%DATA%%',old.dump(payload)).replace('%%PLOT%%',old.get_plotlyjs())
    (out/'scene.html').write_text(page,encoding='utf8')
    if '--no-browser' not in sys.argv:old.webbrowser.open((out/'scene.html').as_uri())
PAGE=r'''<!DOCTYPE html><html lang="ar" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NBV-05 · القرار والحركة</title>
<style>
*{box-sizing:border-box}body{background:#eff3f0;color:#123532;margin:0;font:15px/1.6 Tahoma,Arial}main{max-width:1190px;margin:auto;padding:24px}header,.line{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px}bdi{font-family:Consolas,monospace}h1{font-size:26px;margin:0 0 8px}h2{font-size:17px;margin:0}small,p{color:#486663;margin:4px 0}small{font-size:13px}header bdi{font-weight:bold;letter-spacing:2px}section,.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:14px 0}.grid{grid-template-columns:1fr 1fr}article,section{border:1px solid #d7e3df;background:white;padding:16px;border-radius:16px;min-width:0}select{width:100%;font:inherit;padding:7px;background:white;color:#133934;border:1px solid #c1d4d0;border-radius:8px}label{color:#536b69;font-size:14px}strong{display:block;font:700 24px/1.5 Consolas,monospace;direction:ltr;text-align:right;color:#00695f}.plot{height:285px;direction:ltr}.dark{background:#102e33;color:white}.dark small{color:#c5dcd8}input{width:100%;accent-color:#00917f}#tag{background:#d9eee8;color:#006758;padding:3px 10px;border-radius:8px}#path{font-size:14px;word-break:break-word}footer{font-size:12px;color:#5e716c;overflow-wrap:anywhere}button{border:1px solid #688a86;color:white;border-radius:8px;padding:5px 9px;background:transparent;cursor:pointer}#cards{background:#f9fbfa} @media(max-width:740px){main{padding:10px}section{grid-template-columns:1fr 1fr}.grid{grid-template-columns:1fr}strong{font-size:20px}article,section{padding:12px}h1{font-size:22px}}
</style><main>
<header><h1>كم حركة نوفر مقابل التغطية؟</h1><bdi>FA-MONBV / 05</bdi></header>
<div class="line"><span id="tag">محاكاة محفوظة · دون اتصال</span><small>٣٣ زاوية · صورتان أوليتان · ١٠ قرارات · المقارنة مع MAD دون عقوبة</small></div>
<section><label>المجسم<select id="food"><option value="burger">برغر بالجبنة</option><option value="sandwich">ساندويتش</option><option value="cupcake">كب كيك</option><option value="pancakes">بانكيك · إضافي</option></select></label><label>طريقة الاختيار<select id="key"></select></label><label>وزن الحركة λ<select id="lam" dir="ltr"></select></label><label>بداية المسار المعروض<select id="start" dir="ltr"></select></label></section>
<div class="line"><h2>متوسط ثماني بدايات</h2><small id="weights"></small></div>
<section id="cards"></section>
<div class="grid"><article class="dark"><div class="line"><h2>المسار المختار</h2><button id="reset">منظور البداية</button></div><div class="plot" id="mesh"></div><div class="line"><bdi id="pos"></bdi><small id="shot"></small></div><input id="step" type="range" min="3" max="12" value="3" dir="ltr"><div id="path" dir="ltr"></div></article>
<article><h2>التغطية في البداية المحددة</h2><small>الأخضر للمسار المختار والبرتقالي للمرجع MAD</small><div class="plot" id="curve"></div><p id="part"></p><p id="info"></p></article>
<article><h2>جبهة باريتو · متوسط النتائج</h2><small>الأفضل أعلى اليسار. الأخضر لإعدادات غير مهيمن عليها والبرتقالي لاختيارك.</small><div class="plot" id="pareto"></div></article>
<article><h2>حساسية الطريقة لوزن الحركة</h2><small>اضغط نقطة لتغيير الوزن. الخط المتقطع يمثل متوسط MAD الأصلي.</small><div class="plot" id="sense"></div></article></div>
<footer>التغطية من السطح القابل للرصد. الحركة بالدرجات بعد الصورتين الأوليين. V4 تفضيل يدوي لارتفاع الجبنة. لا قياس لمطابقة فعلية. مجسمات Kenney Food Kit · CC0 · <bdi id="id"></bdi></footer></main>
<script>%%PLOT%%</script><script>
const D=%%DATA%%,$=id=>document.getElementById(id),teal='#007567',orange='#c15a24',cfg={responsive:true,displayModeBar:false},names={mad:'MAD · أبعد اتجاه',raw:'الدعم الأصلي',rel:'الدعم النسبي',V2:'V2 · مطابقة تقديرية',V3:'V3 · مع التنوع',V4:'V4 · جبنة يدوية'};
const fill=(k,a)=>$(k).innerHTML=a.map(([v,t])=>'<option value="'+v+'">'+t+'</option>').join('');
fill('lam',D.ls.map(l=>[l,l]));fill('start',D.ls.map((_,i)=>[i,i*45+'° → '+(i+2)%8*45+'°']));$('lam').value='0.3';$('id').textContent=D.run;
function keys(){let k=$('key').value||'mad';fill('key',Object.entries(names).filter(([a])=>a!='V4'||$('food').value=='burger'));$('key').value=k==='V4'&&$('food').value!='burger'?'rel':k}
function plot(id,rows,x,y,opt={}){Plotly.react(id,rows,{showlegend:false,margin:{l:49,r:12,t:10,b:49},font:{family:'Tahoma,Arial',color:'#476762'},xaxis:{title:{text:x},fixedrange:true,gridcolor:'#ecf1ef',...opt},yaxis:{ticksuffix:'%',fixedrange:true,gridcolor:'#ecf1ef',title:{text:y}}},cfg)}
const eye=()=>({eye:{x:-.7,y:.92,z:.6}}),dot=(x,y)=>({x:[x],y:[y],mode:'markers',marker:{size:13,color:orange,symbol:'circle-open',line:{width:2}}});
function render(){
 const f=$('food').value,b=D.by[f],k=$('key').value,l=+$('lam').value,i=+$('start').value,t=+$('step').value,r=b.find(z=>z.key==k&&z.l==l),m=b.find(z=>z.key=='mad'&&z.l==0),s=r.r[i],a=r.a,y=m.a,sub=b.filter(z=>z.key==k),pc=x=>x.toFixed(2)+'%',fmt=x=>x.toFixed(1)+'°';
 $('weights').textContent='قبل عقوبة الحركة · '+D.weights[k].map((w,j)=>w?['أصلي','نسبي','تنوع','مطابقة','مكوّن'][j]+' '+w:'').filter(Boolean).join(' + ');
 $('cards').innerHTML=[['AUC',pc(a[0])],['تغطية الصورة 12',pc(a[1])],['مجموع الحركة',fmt(a[2])],['توفير الحركة',pc(100*(1-a[2]/y[2]))]].map(([h,v])=>'<div><small>'+h+'</small><strong>'+v+'</strong></div>').join('');
 const path=s.path.slice(0,t),j=path.at(-1),axis={range:[-1.65,1.65],visible:false};
 $('pos').textContent='#'+(j+1)+' · '+D.grid[j].join('° / ')+'°';$('shot').textContent='الصورة '+t+' من 12';$('path').textContent=path.map(v=>v+1).join(' → ');
 const line={type:'scatter3d',mode:'lines+markers',line:{width:4,color:'#83e6cc'},marker:{size:5,color:path.map((v,h)=>h==t-1?'#ffb56e':h<2?'white':'#83e6cc')},text:path.map(v=>'#'+(v+1)),hoverinfo:'text'};['x','y','z'].forEach((v,h)=>line[v]=path.map(j=>D.xyz[j][h]));
 Plotly.react('mesh',[D.mesh[f],line],{showlegend:false,margin:{l:0,r:0,t:0,b:0},paper_bgcolor:'#102e33',scene:{camera:eye(),uirevision:'one',xaxis:axis,yaxis:axis,zaxis:{visible:false,range:[-.9,1.7]},aspectmode:'data'}},{...cfg,scrollZoom:true});
 plot('curve',[s,m.r[i]].map((z,h)=>({x:z.curve.map((_,j)=>j+2),y:z.curve.map(v=>v*100),mode:'lines+markers',line:{color:h?orange:teal,dash:h?'dot':'solid'},name:h?'MAD':k})).concat(dot(t,s.curve[t-2]*100)),'رقم الصورة','',{dtick:1});
 $('part').textContent='التغطية الآن '+pc(s.curve[t-2]*100)+(s.parts.cheese?' · الجبنة '+pc(s.parts.cheese[t-2]*100):'');
 $('info').textContent='الفرق في متوسط AUC عن MAD يساوي '+(a[0]-y[0]).toFixed(2)+' نقطة مئوية.';
 plot('pareto',[{mode:'markers',x:b.map(z=>z.a[2]),y:b.map(z=>z.a[0]),text:b.map(z=>z.key+' λ='+z.l),marker:{color:b.map(z=>z.front?teal:'#adbebd'),size:9}},dot(a[2],a[0])],'الحركة بالدرجات','AUC');
 plot('sense',[{x:D.ls,y:sub.map(z=>z.a[0]),mode:'lines+markers',line:{color:teal}},{x:[0,1],y:[y[0],y[0]],mode:'lines',line:{color:orange,dash:'dot'}},dot(l,a[0])],'λ','AUC')
}
keys();render();$('food').onchange=()=>{keys();render()};for(const id of ['start','lam','key'])$(id).onchange=render;$('step').oninput=render;$('reset').onclick=()=>Plotly.relayout('mesh',{'scene.camera':eye()});$('sense').on('plotly_click',e=>{if(!e.points[0].curveNumber){$('lam').value=e.points[0].x;render()}});
</script></html>'''
if __name__=='__main__':main()
