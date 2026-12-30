"""FA-MONBV NBV-02 presentation only. Run with the lab .venv from its root.

The finished offline snapshot lets a reader compare two preset distributions.
The loopback viewer recomputes inputs via geometry.views without duplicating
camera/projection equations in the browser. No uploads or file-serving routes.
"""
from datetime import datetime, timezone
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import platform
import sys
from urllib.parse import parse_qs, urlsplit
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import numpy as np
import plotly
from plotly.offline import get_plotlyjs
import trimesh
from fa_monbv.geometry import views
from fa_monbv.simulation import reference_scene as ref


# Fixed display presets. Equal budgets for each pair of methods.
ROWS = {10: 2, 24: 3, 50: 5, 100: 5, 200: 8, 500: 10, 1000: 20}
BASE = dict(n=50, low=0, high=90, radius=1.20, hfov=70, a=1, b=10)
NAMES = ("fib", "grid")
def xyz(points):
    return dict(zip("xyz", np.asarray(points).T.tolist()))


def lines(paths, color, width=3, dash="solid"):
    pos = [p for path in paths for p in [*path, (None, None, None)]]
    return dict(type="scatter3d", mode="lines", hoverinfo="skip", **xyz(pos),
                line=dict(color=color, width=width, dash=dash))


def model_data(s):
    m = s.mesh
    colors = ["#%02x%02x%02x" % tuple(c[:3]) for c in m.visual.vertex_colors]
    mesh = dict(type="mesh3d", **xyz(m.vertices), **dict(zip("ijk", m.faces.T.tolist())),
                vertexcolor=colors, flatshading=True, hoverinfo="skip",
                lighting=dict(ambient=.81, diffuse=.52, specular=.04))
    # Coordinates for visually marking the screen axes only.
    z = float(m.bounds[0,2])
    g = np.linspace(-.8,.8,17)
    ground = lines([[(i,-.8,z),(i,.8,z)] for i in g]+
                   [[(-.8,i,z),(.8,i,z)] for i in g],"#cbdcd9",1.35)
    return mesh, ground, colors


def read_controls(query):
    q = parse_qs(query, max_num_fields=10)
    cfg = {k: type(v)(q.get(k,[v])[0]) for k,v in BASE.items()}
    if not (cfg["n"] in ROWS and 0 <= cfg["low"] < cfg["high"] <= 90
            and .85 <= cfg["radius"] <= 1.8 and 35 <= cfg["hfov"] <= 110
            and 1 <= cfg["a"] <= cfg["n"] and 1 <= cfg["b"] <= cfg["n"]):
        raise ValueError("Inputs out of range")
    return cfg


def distribution(cfg, key, scene, colors):
    n = cfg["n"]
    # Candidate generation and camera poses use only public experimental settings.
    v = views.candidates(n,cfg["low"],cfg["high"],rings=ROWS[n] if key=="grid" else None)
    poses = [views.pose(az,el,cfg["radius"]) for az,el in v]
    positions = np.stack([c for c,_ in poses])
    a,b = cfg["a"]-1,cfg["b"]-1
    markers = dict(type="scatter3d",mode="markers",**xyz(positions),
                   marker=dict(size=4.2 if n<200 else 2.6,color="#438e88",opacity=.78),
                   text=[f"#{i+1} · θ {az:.1f}° · φ {el:.1f}°" for i,(az,el) in enumerate(v)],
                   hovertemplate="%{text}<extra></extra>")
    layers = [markers]
    for label,i,color in [("A",a,"#124dab"),("B",b,"#cb4915")]:
        c,r = poses[i]
        right,down,forward = r
        # Display glyph only. These short outlines do not represent the FOV.
        corners = [c+.14*forward+.085*x*right+.055*y*down for x,y in
                   [(1,1),(1,-1),(-1,-1),(-1,1)]]
        layers += [lines([[c,p] for p in corners]+[corners+corners[:1]],color,4),
                   lines([[c,[0,0,0]]],color,3,"dash"),
                   dict(type="scatter3d",mode="markers+text",**xyz([c]),
                        marker=dict(size=6,color=color),text=[label],
                        textposition="top center",textfont=dict(size=19,color=color),
                        hoverinfo="skip")]
    # Reference overlay only. Projected vertices include hidden surfaces.
    uv, mask = views.project(scene.mesh.vertices,*poses[a],hfov=cfg["hfov"])
    return dict(layers=layers,angles=v.tolist(),centers=positions.tolist(),
                distance=views.distance_deg(positions[a],positions[b]),
                above60=int(np.sum(v[:,1]>=60)),
                projection=[[round(float(x),2),round(float(y),2),color]
                            for (x,y),color,ok in zip(uv,colors,mask,strict=True) if ok])


def get_state(cfg,scene,colors):
    return dict(settings=cfg, **{k:distribution(cfg,k,scene,colors) for k in NAMES})


def base_layers(scene):
    mesh,ground,colors=model_data(scene)
    axis = []
    for point,label,clr in [((1.,0,0),"X","#bc4c39"),((0,1.,0),"Y","#188572"),((0,0,1.),"Z","#3d5e91")]:
        signal=lines([[(0,0,0),point]],clr,3)
        signal.update(mode="lines+text",text=["",label,""],textposition="top center",
                      textfont=dict(size=14,color=clr))
        axis.append(signal)
    return [mesh,ground,*axis],colors


def render(cfg,scene,static,colors,online,meta):
    payload = dict(record=meta,base=static,initial=get_state(cfg,scene,colors),live=online)
    return (PAGE.replace("%%DATA%%",json.dumps(payload,allow_nan=False,separators=(",",":")))
            .replace("%%JS%%",get_plotlyjs()).encode("utf-8"))


PAGE = """<!doctype html><html dir="ltr" lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FA-MONBV · NBV-02</title><style>
*{box-sizing:border-box}body{background:#eef3f2;color:#163937;margin:0;font:15px/1.55 Tahoma,Arial,sans-serif}
main{max-width:1430px;margin:auto;padding:18px 3vw}header,footer,.line,.bar,.switch,.row,.pair{display:flex;align-items:center;justify-content:space-between;gap:10px}
header{margin-bottom:16px}h1,h2,p{margin:0}h1{font-size:24px;line-height:1.5}h2{font-size:16px}small,footer,p{font-size:13px;color:#4e6968}
bdi,.latin,output{direction:ltr;unicode-bidi:isolate;font:600 14px/1.55 Consolas,monospace}
header .latin{font-size:19px;letter-spacing:.6px}section{display:grid;grid-template-columns:306px minmax(0,1fr);gap:15px}
aside,article,.card{background:white;border:1px solid #d6e0df;border-radius:16px;padding:18px}
aside{display:flex;flex-direction:column;gap:14px}article{display:flex;flex-direction:column;min-width:0;padding:0;overflow:hidden}
button,select,input{font:inherit;cursor:pointer;accent-color:#00695c}button,select,input[type=number]{padding:6px 9px;border:1px solid #cbdbda;background:white;color:inherit;border-radius:8px}
button:hover,button[aria-pressed=true]{border-color:#00695c;background:#00695c;color:white}
.switch{padding:4px;background:#f0f5f4;border-radius:10px;gap:4px}.switch button{flex:1;font-size:14px}
hr{border:0;border-top:1px solid #e1e9e8;width:100%;margin:0}label{font-size:14px}input[type=range]{display:block;width:100%;direction:ltr}
.pair>label{width:48%}input[type=number],select{display:block;width:100%;direction:ltr;font:600 15px/1.5 Consolas,monospace;margin-top:4px}
.rule{font-size:12px;background:#e8f5ee;color:#156851;border-radius:30px;padding:5px 10px}
.bar{padding:12px 18px;flex-wrap:wrap;border-bottom:1px solid #e9eeee}.bar button{font-size:13px;padding:5px 10px}
#plot{position:absolute;inset:0;direction:ltr}.stage{position:relative;min-height:425px;flex:1}
#notice{color:#9a3a00;font-size:13px}#notice:empty{display:none}.metrics{display:grid;grid-template-columns:repeat(3,1fr);border-top:1px solid #e0eae9;gap:0}
.metric{padding:12px 15px}.metric+.metric{border-inline-start:1px solid #e0eae9}
.a{color:#124dab}.b{color:#b84212}.metric bdi{display:block;font-size:18px}#delta{font-size:25px;color:#00695c}
.bottom{display:grid;grid-template-columns:1.12fr 1fr;gap:15px;margin-top:15px}.card p{margin-top:8px}
canvas{display:block;background:#142c35;border-radius:8px;width:43%;height:auto}
.track{width:100%;background:#ebf0f1;height:10px;border-radius:8px;overflow:hidden;margin:6px 0 12px}.track div{height:100%;background:#078474}
#gr{background:#66798d}.proj{display:flex;gap:14px;align-items:center}.coords{margin:5px 0;font-size:13px;word-break:break-word}
footer{padding:12px 2px;flex-wrap:wrap}input:disabled,select:disabled{opacity:.9;color:#304d4d;cursor:default}#status{font-size:12px;color:#4e6968}
#save{width:100%;font-size:14px}.bar span{white-space:nowrap}fieldset{display:flex;flex-direction:column;gap:11px;border:0;padding:0;margin:0;min-width:0}#freeze{display:none}
@media(max-width:860px){main{padding:10px}section,.bottom{display:flex;flex-direction:column}article{order:-1}aside{padding:14px}header .latin{font-size:15px}h1{font-size:20px}.stage{min-height:390px}.bar{padding:9px}.metric{padding:8px}.metric bdi,#delta{font-size:14px}.metric small{font-size:11px}.proj{flex-wrap:wrap}canvas{width:50%;margin:auto}header{flex-wrap:wrap;margin-bottom:10px}.card{padding:14px}.bar button{font-size:12px}}
</style></head><body><main>
<header><div><small>Camera geometry lab</small><h1>How are viewpoints distributed around the dish?</h1></div><div><div class="latin">FA-MONBV / NBV-02</div><span class="rule" id="mode"></span></div></header>
<section><aside>
<h2>Candidate distribution</h2>
<div class="switch"><button id="fib">Fibonacci</button><button id="grid">Angular grid</button></div>
<fieldset id="inputs">
<label>Number of poses<select id="n"><option>10</option><option>24</option><option>50</option><option>100</option><option>200</option><option>500</option><option>1000</option></select></label>
<div class="pair"><label>Minimum elevation °<input id="low" type="number" step="1" min="0" max="89"></label><label>Maximum elevation °<input id="high" type="number" step="1" min="1" max="90"></label></div>
<label><span class="line">Relative distance <output id="rv"></output></span><input id="radius" type="range" min=".85" max="1.8" step=".05"></label>
<label><span class="line">Horizontal field of view <output id="fv"></output></span><input id="hfov" type="range" min="35" max="110" step="1"></label>
<hr><div class="pair"><label class="a">Camera A<select id="a"></select></label><label class="b">Camera B<select id="b"></select></label></div>
</fieldset><div id="notice" role="alert"></div><p id="freeze">This is a saved snapshot. Try both distributions and rotate the scene. To change settings, launch the local viewer from Python.</p>
<p id="help">Select A by clicking a green point and selecting B from the list. The number of candidates stays fixed when you switch methods.</p>
<button id="save">Save settings and poses JSON</button><span id="status" aria-live="polite"></span>
</aside><article>
<div class="bar"><span><i style="color:#078474">●</i> Candidate &nbsp; <b class="a">● A</b> &nbsp; <b class="b">● B</b></span>
<div class="row"><label><input id="axes" type="checkbox" checked> Axes</label><button id="top">Top view</button><button id="reset">Oblique view</button></div></div>
<div class="stage"><div id="plot"></div></div>
<div class="metrics"><div class="metric a"><small>Azimuth and elevation A</small><bdi id="aa"></bdi></div>
<div class="metric b"><small>Azimuth and elevation B</small><bdi id="bb"></bdi></div>
<div class="metric"><small>Angular distance</small><bdi id="delta"></bdi></div></div>
</article></section>
<div class="bottom">
<div class="card"><h2>How many poses have an elevation of 60° or higher?</h2>
<div class="line" style="margin-top:10px">Fibonacci <bdi id="fibnum"></bdi></div><div class="track"><div id="fr"></div></div>
<div class="line">Angular grid <bdi id="gridnum"></bdi></div><div class="track"><div id="gr"></div></div>
<p>This comparison shows the distribution of viewpoints. It does not measure which method reveals more of the dish.</p></div>
<div class="card proj"><canvas id="image" width="640" height="480"></canvas>
<div><h2>Projected model vertices · A</h2><div class="coords latin" id="coord"></div><small id="inside"></small>
<p>The points show geometric projection only. Occluded points are included until we test visibility in NBV-03.</p></div></div></div>
<footer><span>The center of the dish is the origin · Z points up · The gray grid represents the table</span><bdi>Kenney Food Kit / CC0 · 640 × 480</bdi></footer></main>
<script>%%JS%%</script><script>
const bundle=%%DATA%%, $=id=>document.getElementById(id), plot=$('plot');
let state=bundle.initial,method='fib',serial=0,ready=false;
const oblique=()=>({eye:{x:1.17,y:1.18,z:.86},up:{x:0,y:0,z:1}});
const axis={range:[-1.35,1.35],visible:false,autorange:false};
const layout={paper_bgcolor:'#fdfefd',margin:{t:0,l:0,b:0,r:0},showlegend:false,
scene:{xaxis:axis,yaxis:axis,zaxis:{range:[-.47,1.41],visible:false,autorange:false},
aspectmode:'data',camera:oblique(),dragmode:'turntable',uirevision:'nbv02'}};
const opts={displayModeBar:false,responsive:true,scrollZoom:true};
function choices(n,a,b){
 for(let k of ['a','b']){
  if($(k).options.length!==n)$(k).innerHTML=Array.from({length:n},(_,i)=>'<option value="'+(i+1)+'">#'+(i+1)+'</option>').join('');
  $(k).value=Math.min(n,k==='a'?a:b)
 }
}
const initial=state.settings;
choices(initial.n,initial.a,initial.b);
for(const k of Object.keys(initial)) $(k).value=initial[k];
$('mode').textContent=bundle.live?'Local computation with Python':'Saved offline view';
if(!bundle.live){$('inputs').disabled=true;$('freeze').style.display='block';$('help').hidden=true}
function updateLabels(){
 $('rv').textContent=Number($('radius').value).toFixed(2);
 $('fv').textContent=$('hfov').value+'°'
}
updateLabels();
function render(){
 const s=state.settings,d=state[method],a=s.a-1,b=s.b-1;
 const format=idx=>d.angles[idx].map(x=>x.toFixed(1)+'°').join(' / ');
 $('aa').textContent=format(a);$('bb').textContent=format(b);
 $('delta').textContent=d.distance.toFixed(2)+'°';
 $('coord').textContent='A = ('+d.centers[a].map(x=>x.toFixed(3)).join(', ')+')';
 $('inside').textContent=d.projection.length+' of '+bundle.base[0].x.length+' vertices in frame';
 for(const k of ['fib','grid']){
  $(k).setAttribute('aria-pressed',String(k===method));
  $(k+'num').textContent=state[k].above60+' / '+s.n;
  $(k==='fib'?'fr':'gr').style.width=100*state[k].above60/s.n+'%';
 }
 const ctx=$('image').getContext('2d');
 ctx.clearRect(0,0,640,480);ctx.strokeStyle='#335159';
 ctx.beginPath();ctx.moveTo(320,0);ctx.lineTo(320,480);ctx.moveTo(0,240);ctx.lineTo(640,240);ctx.stroke();
 for(const [x,y,c] of d.projection){ctx.fillStyle=c;ctx.fillRect(x-3,y-3,6,6)}
 const base=bundle.base.map((t,i)=>({...t,visible:i<2||$('axes').checked}));
 const layers=base.concat(d.layers);
 const extent=Math.max(1.35,s.radius*1.12);
 const scene={...layout.scene,xaxis:{...axis,range:[-extent,extent]},yaxis:{...axis,range:[-extent,extent]},zaxis:{...layout.scene.zaxis,range:[-.48,extent]}};
 const config={...layout,scene};
 if(!ready){ready=true;Plotly.newPlot(plot,layers,config,opts);plot.on('plotly_click',ev=>{
  const p=ev.points[0];if(bundle.live&&p.curveNumber===base.length){$('a').value=p.pointNumber+1;refresh()}
 })}else Plotly.react(plot,layers,config,opts);
 $('status').textContent='Displayed poses: '+s.n+' · A #'+s.a+' · B #'+s.b;
}
async function refresh(){
 if(!bundle.live)return;
 const id=++serial; $('save').disabled=true;
 choices(Number($('n').value),Number($('a').value),Number($('b').value));
 const q=new URLSearchParams();
 for(let k of Object.keys(initial))q.set(k,$(k).value);
 if(!$('low').value||!$('high').value||Number($('low').value)>=Number($('high').value)){
  $('notice').textContent='Choose two different limits in ascending order. The previous plot is still visible.';return
 }
 $('notice').textContent='Updating poses…';
 try{
  const res=await fetch('/state?'+q);
  if(!res.ok)throw Error();
  const fresh=await res.json();if(id!==serial)return;
  state=fresh;render();$('notice').textContent='';$('save').disabled=false;
 }catch{if(id===serial)$('notice').textContent='Unable to update the plot. Check the values and the connection to local Python. The previous plot is still visible.'}
}
for(const k of Object.keys(initial)) $(k).onchange=refresh;
for(const k of ['radius','hfov']) $(k).oninput=updateLabels;
for(const k of ['fib','grid']) $(k).onclick=()=>{method=k;render()};
$('axes').onchange=render;
$('top').onclick=()=>Plotly.relayout(plot,{'scene.camera':{eye:{x:0,y:0,z:1.8},up:{x:0,y:1,z:0}}});
$('reset').onclick=()=>Plotly.relayout(plot,{'scene.camera':oblique()});
$('save').onclick=()=>{
 const record={...bundle.record,settings:state.settings,method,angles_deg:state[method].angles,centers:state[method].centers,distance_deg:state[method].distance};
 const link=document.createElement('a');link.href=URL.createObjectURL(new Blob([JSON.stringify(record,null,2)],{type:'application/json'}));
 link.download='nbv02_'+method+'_'+Date.now()+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000)
};
render();
</script></body></html>"""


def main():
    scene=ref.build_reference(ROOT/"workspace"/"assets"/ref.ASSET)
    static,colors=base_layers(scene)
    run=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    out=ROOT/"results"/"nbv02"/run
    out.mkdir(parents=True,exist_ok=False)
    meta=dict(stage="NBV-02",run=run,frame="food_z_up_ccw",units="relative",
              image=[640,480],index_base=1,asset=ref.SHA256,python=platform.python_version(),
              numpy=np.__version__,plotly=plotly.__version__,trimesh=trimesh.__version__,
              code={p.name:sha256(p.read_bytes()).hexdigest()
                    for p in (Path(views.__file__),Path(ref.__file__),Path(__file__))})
    static_page=render(BASE,scene,static,colors,False,meta)
    (out/"scene.html").write_bytes(static_page)
    init=get_state(BASE,scene,colors)
    summary={k:{name:item for name,item in init[k].items()
                if name not in ("projection","layers")} for k in NAMES}
    (out/"scene.json").write_text(json.dumps(dict(**meta,settings=BASE,**summary),indent=2),encoding="utf-8")
    print("Run:",out,flush=True)
    for k in NAMES:
        print(k,"| >=60 deg:",summary[k]["above60"],"| A-B: %.4f deg"%summary[k]["distance"],flush=True)
    if "--snapshot" in sys.argv:
        return
    live=render(BASE,scene,static,colors,True,meta)
    class Viewer(BaseHTTPRequestHandler):
        def do_GET(self):
            path=urlsplit(self.path)
            if self.headers.get("Host") != "127.0.0.1:%s"%self.server.server_port:
                self.send_error(403)
                return
            if path.path=="/":
                body,mime=live,"text/html"
            elif path.path=="/state":
                try:
                    cfg=read_controls(path.query)
                    body=json.dumps(get_state(cfg,scene,colors),allow_nan=False).encode()
                    mime="application/json"
                except (ValueError, TypeError, OverflowError):
                    self.send_error(400)
                    return
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type",mime+"; charset=utf-8")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self,*args):
            pass

    with ThreadingHTTPServer(("127.0.0.1",0), Viewer) as server:
        url="http://127.0.0.1:%d/" % server.server_port
        print("Local viewer:",url,"| Ctrl+C to stop",flush=True)
        if "--no-browser" not in sys.argv:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
