"""NBV-06 offline runner. Reads PoC-01 and optional NBV-05.2 caches only.
Run from the lab with the lab interpreter. No engine or online services.
"""
import argparse
import csv
import hashlib
import json
import platform
import subprocess
from pathlib import Path

import numpy as np
import poc01_viewer as lab
import nbv052_bridge as bridge
from fa_monbv.algorithms.budget import decide
from fa_monbv.algorithms.robust import Robust

EPS = [None, .02, .05, .10]
CASES = {"normal": (180., None), "limit": (75., None),
         "fail": (180., 5), "both": (75., 5)}
BASE = "B12-9062026adda17ab7"


def trace(p, start, eps, case="normal", policy="mix", budget=12):
    cap, fail = CASES[case]
    log = [(int(i), True) for i in start]
    steps = []
    while True:
        status, j, upper = decide(p, log, epsilon=eps, max_move=cap,policy=policy,budget=budget)
        steps.append(dict(at=len(log), status=status, j=j, upper=upper))
        if j is None:
            break
        log.append((j, len(log) + 1 != fail))
    return dict(log=log, steps=steps, reason=status, attempts=len(log),
                accepted=sum(ok for _, ok in log), upper=upper,
                motion=sum(float(p.dist[x[0], y[0]]) for x, y in zip(log, log[1:])))


def path(p, start, method, n):
    ids = list(start)
    while len(ids) < n:
        ids.append(int(p.decide(method, ids)[0]))
    return ids


def coverage(f, log):
    mask = np.zeros_like(f["omega"], dtype=bool)
    total = f["w"][f["omega"]].sum()
    curve = []
    for i, ok in log:
        if ok:
            mask |= f["m"][i]
        curve.append(float(100 * f["w"][mask].sum() / total))
    return curve


def simulate():
    _, foods = lab.read_pack(False)
    p = Robust(lab.GRID)
    records = []
    for i in range(8):
        start = [8+i, 8+(i+2)%8]
        for case in CASES:
            baseline = trace(p, start, None, case)
            if case == "normal":
                if [j for j, _ in baseline["log"]] != path(p, start, "mix", 12):
                    raise ValueError("Mix path mismatch")
            for eps in EPS:
                t = trace(p, start, eps, case)
                n = t["attempts"]
                if t["log"] != baseline["log"][:n]:
                    raise ValueError("Not a paired prefix")
                mad = path(p, start, "mad", n) if case == "normal" else None
                for food, f in foods.items():
                    curve = coverage(f, t["log"])
                    full = coverage(f, baseline["log"])
                    other = coverage(f, [(j, True) for j in mad]) if mad else None
                    records.append(dict(food=food, start=i, case=case, eps=eps, **t,
                        curve=curve, full=full, mad=other, mad_ids=mad, final=curve[-1],
                        lost=full[-1]-curve[-1], saved=len(full)-n,
                        vs_mad=curve[-1]-other[-1] if mad else None))
    return records


def digest(obj):
    return hashlib.sha256(bridge.dump(obj).encode()).hexdigest()


def read_plan(folder):
    m = bridge.load(folder/"plan.json")
    if (m["stage"] != "NBV-05.2" or m["tests"] != bridge.TEST or m["pool"] != bridge.POOL
            or folder.name != f'B{m["budget"]}-{digest(m)[:16]}'
            or len(m["angles"]) != 81 or not m["hashes"]):
        raise ValueError("Incompatible plan " + folder.name)
    return m


def compatible(m, base):
    keys = "frames tests pool angles options run cv numpy_engine engine_python".split()
    def hashes(d):
        return {k:v for k,v in d["hashes"].items()
                if "/src/fa_monbv/" not in k.replace(chr(92), "/").lower()}
    return all(m[k] == base[k] for k in keys) and hashes(m) == hashes(base) and bool(hashes(m))


def match(root, base, ids):
    n = len(ids)
    folders = [root/BASE] if n == 12 else sorted(root.glob(f"B{n}-*"))
    for folder in folders:
        job = folder/("job-" + digest(ids)[:16])
        if not (job/"ok.json").is_file():
            continue
        m = read_plan(folder)
        if m["budget"] != n or not compatible(m, base) or ids not in m["paths"].values():
            continue
        d = bridge.load(job/"ok.json")
        if (d["train"] != ids or d["fingerprint"] != digest(m)
                or d["sha"] != bridge.sha(job/"mesh.glb")
                or d["summary"]["options"] != m["options"]):
            raise ValueError("Cached job mismatch " + str(job))
        scores = bridge.validate(d, n)
        return dict(source=folder.name, mean=float(np.mean(scores)),
                    worst=min(scores), weak3=float(np.mean(sorted(scores)[:3])))
    return None


def replay(root):
    if not (root/BASE/"plan.json").exists():
        return dict(status="no_anchor", rows=[])
    base = read_plan(root/BASE)
    if base["budget"] != 12:
        raise ValueError("Expected 12 photos")
    p = Robust(base["angles"])
    trials = [trace(p, [0], eps) for eps in EPS]
    paths = [[base["pool"][j] for j, ok in t["log"] if ok] for t in trials]
    if paths[0] != base["paths"]["mix"]:
        raise ValueError("Replay mismatch with archived Mix")
    rows = []
    for eps, t, ids in zip(EPS, trials, paths):
        metrics = match(root, base, ids)
        rows.append(dict(eps=eps, ids=ids, metrics=metrics, **t))
        print("Pizza", eps, "B", len(ids), t["reason"], metrics or "no exact cached result")
    return dict(status="offline_shared_geometry", rows=rows)


def summarize(rows, out):
    result = []
    for food in sorted({r["food"] for r in rows}):
        for case in CASES:
            for eps in EPS:
                s = [r for r in rows if (r["food"],r["case"],r["eps"]) == (food,case,eps)]
                row = dict(food=food, case=case, epsilon=eps, starts=len(s))
                for k in ("attempts","accepted","motion","saved","final","lost","vs_mad"):
                    row[k] = round(float(np.mean([r[k] for r in s])), 5) if s[0][k] is not None else None
                row["max_loss_pp"] = max(r["lost"] for r in s)
                row["blocked"] = sum(r["reason"]=="blocked" for r in s)
                result.append(row)
                if case=="normal":
                    print(food, eps, "n",row["attempts"],"loss_pp",row["lost"],"vs_MAD_pp",row["vs_mad"])
    with (out/"summary.csv").open("x",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(result[0]))
        w.writeheader()
        w.writerows(result)


def compare(out, use_pizza):
    _, foods = lab.read_pack(False)
    root = lab.ROOT/"results"/"nbv052"/"pizza"
    base = read_plan(root/BASE) if use_pizza else None
    data = []
    for domain in (["simulation","pizza"] if base else ["simulation"]):
        real = domain == "pizza"
        p = Robust(base["angles"] if real else lab.GRID)
        starts = [[0]] if real else [[8+i,8+(i+2)%8] for i in range(8)]
        for cap in (4,6,8,10,12,16,20):
            for policy in ("mad","mix","switch"):
                for seed, start in enumerate(starts):
                    full = None
                    for eps in (None,.05):
                        t = trace(p,start,eps,policy=policy,budget=cap)
                        ids = [j for j,ok in t["log"] if ok]
                        if eps is None:
                            full = ids
                        elif ids != full[:len(ids)]:
                            raise ValueError("prefix mismatch")
                        if real:
                            ids = [base["pool"][j] for j in ids]
                            if cap==12 and eps is None and policy!="switch" and ids!=base["paths"][policy]:
                                raise ValueError("anchor mismatch")
                        r = dict(domain=domain,cap=cap,policy=policy,start=seed,epsilon=eps,
                                 attempts=len(ids),reason=t["reason"],degrees=t["motion"],
                                 ids=" ".join(map(str,ids)),upper=t["upper"])
                        if real:
                            metrics=match(root,base,ids)
                            data.append(dict(**r,food="pizza",coverage=None,**(metrics or {})))
                            if cap==12:
                                print("Pizza",policy,eps,len(ids),metrics or "unmeasured")
                        else:
                            for name,f in foods.items():
                                data.append(dict(**r,food=name,coverage=coverage(f,t["log"])[-1]))
    with (out/"policies.csv").open("x",encoding="utf-8-sig",newline="") as fp:
        w=csv.DictWriter(fp,fieldnames=list(data[0])+["source","mean","worst","weak3"])
        w.writeheader()
        w.writerows(data)
    for food in foods:
        for policy in ("mad","mix","switch"):
            for eps in (None,.05):
                rows=[r for r in data if r["food"]==food and r["cap"]==12 and r["policy"]==policy and r["epsilon"]==eps]
                print(food,policy,eps,*[round(float(np.mean([r[k] for r in rows])),3) for k in ("attempts","coverage","degrees")])


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--simulation-only",action="store_true")
    args=parser.parse_args()
    out=lab.ROOT/"results"/"nbv06"/lab.now()
    out.mkdir(parents=True)
    rows=simulate()
    lab.save(out/"simulation.json",rows)
    summarize(rows,out)
    pizza=dict(status="disabled",rows=[])
    if not args.simulation_only:
        try:
            pizza=replay(lab.ROOT/"results"/"nbv052"/"pizza")
        except (KeyError, ValueError, OSError, TypeError, IndexError) as e:
            pizza=dict(status="invalid_cache",error=str(e),rows=[])
        print("Pizza status",pizza["status"])
    lab.save(out/"pizza.json",pizza)
    source=lab.ROOT/"src"/"fa_monbv"
    files=[Path(__file__).resolve(),Path(lab.__file__).resolve(),Path(bridge.__file__).resolve(),
           *sorted(source.rglob("*.py"))]
    try:
        head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=lab.ROOT,stderr=subprocess.DEVNULL,text=True).strip()
    except (OSError,subprocess.CalledProcessError):
        head=None
    lab.save(out/"manifest.json",dict(stage="NBV-06",comparison=dict(caps=[4,6,8,10,12,16,20],eps=[None,.05],policies=["mad","mix","switch"]),python=platform.python_version(),
        numpy=np.__version__,git_base=head,files={p.relative_to(lab.ROOT).as_posix():bridge.sha(p) for p in files},
        pack=lab.CHECK,eps=EPS,cases=CASES,cap=12,min_ok=4,tie_seed=42,grid=lab.GRID.tolist(),
        first_pair="33 directions, starts 8+i and 8+(i+2)%8. Cap after seeds.",
        evidence="simulation. Separate optional pizza replay with shared geometry.",pizza=pizza["status"]))
    data=lab.dump(dict(rows=rows,pizza=pizza)).replace("<",r"\u003c")
    (out/"scene.html").write_text(PAGE.replace("__DATA__",data),encoding="utf8")
    compare(out,pizza["status"]=="offline_shared_geometry")
    print(out/"scene.html")
    if pizza["status"]=="invalid_cache":
        raise SystemExit(pizza["error"])


PAGE=r'''<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FA-MONBV · NBV-06</title>
<style>
*{box-sizing:border-box}body{background:#eff4f2;color:#133336;font:16px/1.6 Tahoma,Arial,sans-serif;margin:0}main{width:min(1120px,94%);margin:26px auto}
header,.row,.chips{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
h1,h2,p{margin:0}h1{font-size:clamp(24px,3vw,36px)}h2{font-size:18px}small,p,label{color:#4a6464}b{color:#00695e}code,strong{font-family:Consolas,monospace}
section,.stat{margin:14px 0;background:white;border:1px solid #d4e1dd;border-radius:15px;padding:18px}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}.stat{margin:0}.stat:first-child{background:#064e4b;color:white}.stat:first-child small{color:#ccf8e8}
strong{display:block;direction:ltr;text-align:right;font-size:26px;margin-top:4px}select{display:block;width:100%;font:inherit;color:#133336;background:white;padding:7px;border-radius:8px;border:1px solid #c6d8d4;margin-top:5px}
.chips{justify-content:flex-start;gap:17px;font-size:14px}svg{width:100%;display:block;direction:ltr}svg text{direction:ltr;unicode-bidi:isolate}#path{overflow-wrap:anywhere;color:#005f56;font-weight:bold}#pizza{overflow:auto}
td,th{padding:8px;text-align:right;border-bottom:1px solid #dee8e6;white-space:nowrap}table{width:100%;border-collapse:collapse}
@media(max-width:680px){.grid{grid-template-columns:1fr 1fr;gap:8px}section,.stat{padding:12px}strong{font-size:21px}#graph{overflow:auto}svg{min-width:570px}}
</style><main>
<header><div><b>مختبر اختيار زوايا تصوير الطعام</b><h1>متى نتوقف عن التصوير مع Mix؟</h1></div><div dir="ltr"><code>FA-MONBV / NBV-06</code><br>محاكاة محفوظة · ١٢ محاولة كحد أقصى</div></header>
<section class="grid">
<label>الوجبة<select id="food"><option value="burger">برغر</option><option value="sandwich">ساندويش</option><option value="cupcake">كب كيك</option></select></label>
<label>شرط التجربة<select id="scenario"><option value="normal">دون عوائق</option><option value="limit">حد الحركة 75°</option><option value="fail">فشل المحاولة الخامسة</option><option value="both">القيد والفشل معًا</option></select></label>
<label>حد المنفعة الهندسية المتبقية<select id="eps" dir="ltr"><option value="null">Off</option><option>0.02</option><option selected>0.05</option><option>0.1</option></select></label>
<label>سمت البداية<select id="start" dir="ltr"></select></label></section>
<div class="grid" id="cards"></div>
<section><div class="row"><h2>التغطية المرجعية حسب عدد المحاولات</h2><div id="legend" class="chips"></div></div><div id="graph"></div>
<div class="row"><b id="stop"></b><code id="path" dir="ltr"></code></div><p id="note"></p></section>
<section><h2>ما الذي تعرفه الخوارزمية؟</h2><p>تعرف اتجاهات الكاميرا والمحاولات المقبولة. نحسب التغطية من أقنعة الرؤية بعد تثبيت القرارات. حد المنفعة يخص مؤشر Mix الهندسي فقط. يطبّق قيد الحركة بعد اللقطتين الأوليين، ويعني الرمز × أن المحاولة فشلت. أرقام المواضع تبدأ من الصفر.</p></section>
<section id="pizza"></section></main>
<script>
const data=__DATA__, $=id=>document.getElementById(id), fmt=x=>x.toFixed(2);
for(let i=0;i<8;i++)$('start').add(new Option(i*45+'°',i))
const reason={low_return:'توقف لانخفاض المنفعة المتبقية',budget:'نفدت الميزانية',blocked:'لا حركة متاحة',exhausted:'انتهت الزوايا'};
function draw(){
 const r=data.rows.find(r=>r.food===$('food').value && r.start===+$('start').value && r.case===$('scenario').value && r.eps===JSON.parse($('eps').value));
 $('cards').innerHTML=[['المحاولات المستخدمة',r.attempts+' / 12'],['الصور المقبولة',r.accepted],['التغطية المرجعية',fmt(r.final)+'%'],['الخسارة أمام Mix دون توقف مبكر',fmt(r.lost)+' pp']].map(([k,v])=>'<div class="stat"><small>'+k+'</small><strong>'+v+'</strong></div>').join('');
 const x=i=>64+i*76,y=v=>252-2.22*v;
 let s='<svg dir="ltr" viewBox="0 0 940 296" font-family="Arial" font-size="14" fill="#4b6869">';
 for(let v=0;v<=100;v+=20)s+='<path stroke="#dee9e6" d="M64 '+y(v)+'H900"/><text text-anchor="end" x="54" y="'+(y(v)+5)+'">'+v+'%</text>';
 for(let i=0;i<12;i++)s+='<text x="'+x(i)+'" y="278" text-anchor="middle">'+(i+1)+'</text>';
 const lines=[['Mix دون توقف مبكر',r.full,'#be600d','6 4'],['MAD بميزانية مساوية',r.mad,'#4460b4','3 5'],['قرار التوقف',r.curve,'#007964','']];
 $('legend').innerHTML='';
 for(const [name,arr,c,d] of lines){
 if(!arr)continue;
 $('legend').innerHTML+='<b style="color:'+c+'">● '+name+'</b>';
 s+='<polyline fill="none" stroke="'+c+'" stroke-width="3" stroke-dasharray="'+d+'" points="'+arr.map((v,i)=>x(i)+','+y(v)).join(' ')+'"/>';
 arr.forEach((v,i)=>{s+='<circle cx="'+x(i)+'" cy="'+y(v)+'" r="4" fill="'+c+'"><title>'+fmt(v)+'%</title></circle>'})
 }
 $('graph').innerHTML=s+'</svg>';
 $('stop').textContent=reason[r.reason];
 $('path').textContent=r.log.map(([i,ok])=>i+(ok?'':'×')).join(' → ');
 $('note').textContent='التوفير مقارنة بالمسار المقابل '+r.saved+' محاولة. '+(r.reason==='budget'?'الحد أصبح صفرًا لنفاد المحاولات.':'الحد الأعلى المتبقي '+r.upper.toFixed(4)+'. ')+(r.mad?' تغطية MAD عند العدد نفسه '+fmt(r.mad.at(-1))+'%.':'');
}
document.querySelectorAll('select').forEach(el=>el.onchange=draw);draw();
const box=$('pizza');
box.innerHTML='<h2>البيتزا الحقيقية · إعادة تشغيل منفصلة</h2>';
if(data.pizza.rows.length){
 box.innerHTML+='<p>طبق واحد بمعايرة مشتركة. تظهر الجودة فقط عند تطابق ترتيب الصور وإعدادات التجربة مع نتيجة محفوظة. القيم بالنسب المئوية.</p><table><tr><th>الحد</th><th>الصور</th><th>متوسط IoU</th><th>الأضعف</th><th>متوسط أضعف ثلاث</th></tr>'+data.pizza.rows.map(r=>'<tr><td>'+(r.eps??'Off')+'</td><td>'+r.attempts+'</td>'+(r.metrics?['mean','worst','weak3'].map(k=>'<td>'+fmt(r.metrics[k])+'</td>').join(''):'<td colspan="3">لا توجد نتيجة مطابقة</td>')+'</tr>').join('')+'</table>'
}else box.innerHTML+='<p>لا يتضمن هذا العرض قياسات للبيتزا.</p>'
</script></html>'''
if __name__=="__main__":
    main()
