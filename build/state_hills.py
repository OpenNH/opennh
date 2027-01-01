"""python3 build/state_hills.py fetch | paste   The places with no town government (Mount Washington and the rest) for the statewide map.
fetch: state 2023 air photo at 2 m (NH GRANIT, UNH) and USGS 3DEP ground height at 20 m, into raw/nh/hills. Can be restarted. paste: puts them into the statewide photo and height map, and writes the close-up photo squares."""
import sys,io,json,time,threading,urllib.parse,urllib.request
import numpy as np
from PIL import Image
from concurrent.futures import ThreadPoolExecutor
from state_bake import R,OUT,OX,OY,W4,H4,WH,HH,CX,CY,S as ST,draw,mm,safe,dump,ROOT
D=R/'hills';S=1140;CAP=350e6;PL=[q for q in ST if not q.get('s')];PO=[[(x*10,y*10) for x,y in zip(r[::2],r[1::2])] for q in PL for r in q['p']]
def squares():
    m=draw((W4*4//60,H4*4//60),OX,OY,60,PO);n=S//60;j,i=np.nonzero(m);return sorted({(int(a)//n,int(b)//n) for a,b in zip(i,j)})
def blocks():   # 512 x 512 heights, 20 m apart
    z=np.load(R/'hole.npy');m=draw((WH,HH),OX,OY,20,PO)|z;j,i=np.nonzero(m);return sorted({(int(a)//512,int(b)//512) for a,b in zip(i,j)})
got=[sum(f.stat().st_size for f in D.glob('*')) if D.exists() else 0];lock=threading.Lock()
def get(u,f,tiff=False):
    if f.exists(): return
    for k in range(5):
        if got[0]>CAP: raise SystemExit('reached the size limit')
        try:
            b=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=120).read();im=Image.open(io.BytesIO(b));im.load()
            with lock: got[0]+=len(b)
            t=safe(f).with_suffix('.part');t.write_bytes(b);t.rename(f);return
        except SystemExit: raise
        except Exception as e: err=e;time.sleep(2+4*k)
    raise RuntimeError(f'{f.name}: {err!r}')
def photo(q):
    i,j=q;x,y=OX+i*S,OY-j*S;get('https://nhgeodata.unh.edu/image/rest/services/ImageServices/NH_NAIP_2023_30cm/ImageServer/exportImage?'+urllib.parse.urlencode({'bbox':f'{x},{y-S},{x+S},{y}','bboxSR':26919,'imageSR':26919,'size':'570,570','format':'jpg','bandIds':'0,1,2','compressionQuality':88,'f':'image'}),D/f'p_{i}_{j}.jpg')
def height(q):
    i,j=q;x,y=OX+i*10240-10,OY-j*10240+10;get('https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage?'+urllib.parse.urlencode({'bbox':f'{x},{y-10240},{x+10240},{y}','bboxSR':26919,'imageSR':26919,'size':'512,512','format':'tiff','pixelType':'F32','interpolation':'RSP_BilinearInterpolation','f':'image'}),D/f'h_{i}_{j}.tif')
def fetch():
    t=time.time();P,B=squares(),blocks();print('photo squares',len(P),'height blocks',len(B),flush=True);bad=[]
    def run(a):
        try: a[0](a[1])
        except Exception as e: bad.append(str(e)[:120])
    J=[(height,q) for q in B]+[(photo,q) for q in P]
    with ThreadPoolExecutor(8) as ex:
        for k,_ in enumerate(ex.map(run,J)):
            if k%200==0: print(k,round(got[0]/1e6),'MB',round(time.time()-t),'s',flush=True)
    print('done',round(got[0]/1e6),'MB',round(time.time()-t),'s, failed',len(bad),bad[:4])
def paste():
    Z=mm('height.raw','f4',(HH,WH));m=draw((WH,HH),OX,OY,20,PO);hole=np.load(R/'hole.npy');gap=[]
    for i,j in blocks():
        a=np.asarray(Image.open(D/f'h_{i}_{j}.tif'),dtype='f4');s=(slice(j*512,min(HH,(j+1)*512)),slice(i*512,min(WH,(i+1)*512)));a=a[:s[0].stop-s[0].start,:s[1].stop-s[1].start];ok=np.isfinite(a)&(np.abs(a)<2500);old=Z[s].copy();k=(old!=0)&~hole[s]&ok&~m[s]
        if k.any(): gap.append(np.abs(a[k]-old[k]))
        k=(m[s]|hole[s])&ok;v=Z[s];v[k]=a[k]
    g=np.concatenate(gap);print('height against the towns next door: middle gap %.2f m, 95%% within %.1f m'%(np.median(g),np.percentile(g,95)))
    tone=np.array(json.load(open(ROOT/'build/tone.json')),np.uint8);P=mm('photo.raw','u1',(H4,W4,3));K=mm('have.raw','u1',(H4,W4));have=[]
    def one(q):
        i,j=q;a=np.asarray(Image.open(D/f'p_{i}_{j}.jpg').convert('RGB'));a=np.dstack([tone[c][a[...,c]] for c in range(3)]);Image.fromarray(a).save(safe(OUT/'hills'/f'g_{i}_{j}.webp'),quality=55,method=5);b=np.asarray(Image.fromarray(a).resize((285,285),Image.BOX));x,y=i*285,j*285;n=draw((285,285),OX+i*S,OY-j*S,4,PO)|(K[y:y+285,x:x+285]==0);P[y:y+285,x:x+285][n]=b[n];K[y:y+285,x:x+285][n]=1;return f'{i}_{j}'
    with ThreadPoolExecutor(8) as ex: have=list(ex.map(one,squares()))
    dump(R/'hills.json',{'n':'','h':' '.join(have),'g':[OX-CX,CY-OY],'b':[[round(c) for x,y in p for c in(x-CX,CY-y)] for p in PO]});print('squares',len(have),'MB',round(sum(f.stat().st_size for f in (OUT/'hills').glob('*'))/1e6))
if __name__=='__main__': dict(fetch=fetch,paste=paste)[sys.argv[1]]()
