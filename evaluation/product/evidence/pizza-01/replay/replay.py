from pathlib import Path
import numpy as np,cv2,json
from PIL import Image
from ai import food_mask,outline_hull as oh,textured_ar
from integration.e06.bridge import runtime
cv2.setNumThreads(2)
root=Path('.local/pizza-replay-7153')
m=root/'colour'
m.mkdir(parents=True,exist_ok=True)
d=next(Path('.local/phone-live-5198/runs').glob('715*'))
src=d/'input'
def mask(im):
 h,w=im.shape[:2]
 H,S,V=cv2.split(cv2.cvtColor(im,cv2.COLOR_BGR2HSV))
 b=((S>63)&(H<32)&(V>32)).astype('uint8')
 b[:int(h*.20)]=0;b[int(h*.87):]=0
 b=cv2.morphologyEx(b,cv2.MORPH_OPEN,cv2.getStructuringElement(2,(7,7)))
 b=cv2.morphologyEx(b,cv2.MORPH_CLOSE,cv2.getStructuringElement(2,(11,11)))
 contours=cv2.findContours(b,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]
 c=max(contours,key=lambda c:cv2.contourArea(c)/(1+abs(cv2.pointPolygonTest(c,(w/2,h/2),True) if cv2.pointPolygonTest(c,(w/2,h/2),False)<0 else 0)))
 return cv2.drawContours(np.zeros_like(b),[c],0,255,-1)

for p in sorted(src.glob('*.jpg')):
 f=m/(p.name+'.png')
 if not f.exists():assert cv2.imwrite(str(f),mask(cv2.imread(str(p))))
v,o,c=oh.load(src,m,d/'outline-hull-v2/output/work/sparse/0')
assert len(v)==90
test=list(range(5,90,10))
pool=[i for i in range(90) if i not in test]
u=oh.table_up(v,c,0)[0]
A=oh.surface.frame(u)
r=(np.array([x.centre for x in v])-np.median(c['food'],axis=0))@A.T
az=np.degrees(np.arctan2(r[:,2],r[:,0]))%360
el=np.degrees(np.arcsin(r[:,1]/np.linalg.norm(r,axis=1)))
print(el.min(),el.max(),az[::10])
P=runtime()[0](list(zip(az[pool],el[pool])))
sets={}
for method in ['mad','support','shape']:
 ids=[0]
 while len(ids)<12:ids.append(int(P.decide(method,ids,h=0.2)[0]))
 sets[method]=[pool[i] for i in ids]
ids=[0]
for k in range(1,12):ids.append(min((i for i in pool if i not in ids),key=lambda i:abs((az[i]-az[0]-30*k+180)%360-180)))
sets['uniform']=ids
for i in range(3):sets['random'+str(i)]=[0]+np.random.default_rng(42+i).choice(pool[1:],11,replace=False).tolist()
print(sets)
opt=oh.Options(voxels=112,texture_size=1024,faces=18000,misses=1)
def score(views,outlines,verts,faces,uvs,texture):
 rows=[];tiles=[]
 for view,food in zip(views,outlines):
  im,draw=oh.surface.render_view(view,verts,faces,uvs,texture)
  draw=draw.astype(bool)
  both=draw&food
  rows.append([float(both.sum()/(draw|food).sum()),float(oh.surface.psnr(view.image,im,both)),float(both.sum()/food.sum())])
  im[~draw]=35
  tiles.append(cv2.resize(im[250:970],(180,180),interpolation=cv2.INTER_AREA))
 cv2.imwrite(str(root/(name+'.jpg')),np.hstack(tiles)[:,:,::-1])
 return dict(rows=rows,median=np.median(rows,axis=0).tolist())
oh.score=score
for name,sel in sets.items():
 f=root/(name+'.json')
 if f.exists():continue
 idx=sel+test
 s,mesh=oh.build([v[i] for i in idx],[o[i] for i in idx],c,opt,[v[i].name for i in test])
 if mesh:
  jpg=cv2.imencode('.jpg',mesh['texture'][:,:,::-1])[1].tobytes()
  (root/(name+'.glb')).write_bytes(textured_ar.glb(mesh['positions'],mesh['faces'],mesh['uvs'],jpg))
 print(name,s.get('held_out',{}).get('median'),s.get('point_depth'),s.get('reason'))
 f.write_text(json.dumps(dict(train=sel,test=test,summary=s),indent=1))
