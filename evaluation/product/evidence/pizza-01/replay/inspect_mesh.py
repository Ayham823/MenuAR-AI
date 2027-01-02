from ai import surface,textured_ar
import cv2,numpy as np,json,hashlib
from pathlib import Path
root=Path('.local/pizza-replay-7153')
rows=[]
for name in ['uniform','mad','support','shape','random0','random1','random2']:
 data=(root/(name+'.glb')).read_bytes()
 d=textured_ar.read_glb(data)
 p=d['positions'];f=d['faces'];uv=d['uvs']
 _,ix=np.unique(p,axis=0,return_inverse=True)
 t=ix.reshape(-1)[f]
 ed=np.sort(np.concatenate([t[:,[0,1]],t[:,[1,2]],t[:,[2,0]]]),axis=1)
 counts=np.unique(ed,axis=0,return_counts=True)[1]
 s=json.loads((root/(name+'.json')).read_text())['summary']
 z=np.array(s['held_out']['rows'])
 print(name,hashlib.sha256(data).hexdigest()[:8],len(f),sum(counts!=2),np.round(np.r_[np.median(z,axis=0),z[:,0].min(),s['point_depth']['median_share_of_width']],4))
 tex=cv2.imdecode(np.frombuffer(d['texture'],np.uint8),1)
 p=p-(p.min(0)+p.max(0))/2
 p/=np.linalg.norm(p,axis=1).max()
 tiles=[]
 for a,b in [(0,80),(60,25),(160,8),(280,10)]:
  a,b=np.radians([a,b])
  r=np.array([np.cos(a),0,-np.sin(a)])
  w=-np.array([np.sin(a)*np.cos(b),np.sin(b),np.cos(a)*np.cos(b)])
  V=surface.View('',np.zeros((170,210,3),np.uint8),np.array([[300.,0,105],[0,300.,85],[0,0,1]]),np.array([r,np.cross(w,r),w]),np.array([0.,0.,3.9]))
  im,mask=surface.render_view(V,p,f,uv,tex)
  im[mask==0]=35
  tiles.append(im)
 row=np.hstack(tiles)
 cv2.putText(row,name,(6,20),0,.55,(255,255,255),1,cv2.LINE_AA)
 rows.append(row)
cv2.imwrite(str(root/'comparison.png'),np.vstack(rows))
