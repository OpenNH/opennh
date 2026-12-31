"""python3 build/ground.py <slug>   State 2023 aerial (NAIP, 1 m) and the laser survey -> ground/base.webp, g_I_J.webp, tiles.json, trees.png
The 2023 photo is paler than the one the engine was tuned on, so one fixed color curve (build/tone.json, measured once on Salem) is applied to every town."""
import json,math,sys,subprocess,tempfile,pathlib,shutil
import numpy as np
from PIL import Image,ImageDraw
from scipy import ndimage as nd
from concurrent.futures import ThreadPoolExecutor
from common import ROOT,safe,dump
Image.MAX_IMAGE_PIXELS=None
slug=sys.argv[1];ONLY=next((set(a[7:].split(',')) for a in sys.argv if a[:7]=='--only='),None);   # names of the photo squares to write again; the rest stay as they are
D=ROOT/'site/towns'/slug;RAW=ROOT/'raw'/slug;O=D/'ground';J=lambda n:json.load(open(D/n));t,net,B,geo=J('town.json'),J('net.json'),J('buildings.json'),J('geo.json');T=t['terrain'];X0,Z0=T['x0'],T['z0'];W,L=int(T['nx']*T['c']),int(T['nz']*T['c'])
m=json.load(open(RAW/'naip/done'));S=m['S'];TX,TZ=int(m['x0']-geo['E0']),int(geo['N0']-m['y1']);tone=np.array(json.load(open(ROOT/'build/tone.json')),np.uint8)
if O.exists() and ONLY is None: shutil.rmtree(safe(O))
safe(O/'x');wm=lambda i,j:Image.new('L',(S,S))
def one(q):
    i,j=q;f=RAW/f'naip/{i}_{j}.jpg';im=Image.open(f).convert('RGB');sharp=im.size[0]==S;a=np.asarray(im if sharp else im.resize((S,S),Image.BILINEAR));a=np.dstack([tone[c][a[...,c]] for c in range(3)]);ox,oz=TX+i*S,TZ+j*S;w=Image.new('L',(S,S));d=ImageDraw.Draw(w)
    for p in t['water']:
        d.polygon([(x-ox,z-oz) for x,z in zip(p['p'][::2],p['p'][1::2])],fill=255)
        for h in p['h']: d.polygon([(x-ox,z-oz) for x,z in zip(h[::2],h[1::2])],fill=0)
    if w.getbbox(): k=nd.gaussian_filter(np.asarray(w).astype('f4')/255,1.5)[...,None]*.92;a=(a*(1-k)+np.array([44,72,82],'f4')*k).astype('u1')
    im=Image.fromarray(a);small=im.resize((S//4,S//4),Image.BOX)
    if not sharp: return i,j,small,0
    if ONLY is not None and f'{i}_{j}' not in ONLY: return i,j,small,1
    g=tempfile.mktemp('.png');im.save(g,compress_level=1);subprocess.run(['cwebp','-quiet','-q','50','-m','5',g,'-o',str(O/f'g_{i}_{j}.webp')],check=True);pathlib.Path(g).unlink();return i,j,small,1
base=Image.new('RGB',(W//4,L//4),(74,90,52));have=[tuple(q) for q in m['have']];fine=[]
with ThreadPoolExecutor(6) as ex:
    for i,j,im,sh in ex.map(one,have): fine+=[f'{i}_{j}']*sh;base.paste(im,((TX+i*S-X0)//4,(TZ+j*S-Z0)//4))
dump(O/'tiles.json',{'x0':TX,'z0':TZ,'s':S,'have':fine});g=tempfile.mktemp('.png');k=max(base.size)/4096;base=base if k<=1 else base.resize((round(base.size[0]/k),round(base.size[1]/k)),Image.LANCZOS);base.save(g);subprocess.run(['cwebp','-quiet','-q','66','-m','6',g,'-o',str(O/'base.webp')],check=True);pathlib.Path(g).unlink()
# trees: every high point over 4 m in the laser survey that is not a roof, a road or water
z=np.load(RAW/'tall.npz');H=z['z'].astype('f4')/100;lx,lz=float(z['x0'])-geo['E0'],geo['N0']-float(z['y1']);h,w=H.shape;no=Image.new('1',(w,h));d=ImageDraw.Draw(no);P=lambda p:[((a-lx)/2,(b-lz)/2) for a,b in zip(p[::2],p[1::2])]
for e in net['edges']: d.line(P(e['p']),fill=1,width=max(2,round((max(11 if e['c']<=3 else 7,e['w']*.3048)+4)/2)))
for b in B:
    f=b[4]
    if isinstance(f[0],list):
        for x,y,an,l,ww in f:
            c,s,l,ww=math.cos(an),math.sin(an),l/2+2.5,ww/2+2.5;d.polygon([((x+u*c-v*s-lx)/2,(y+u*s+v*c-lz)/2) for u,v in((l,ww),(l,-ww),(-l,-ww),(-l,ww))],fill=1)
    else: d.polygon(P(f),fill=1);d.line(P(f+f[:2]),fill=1,width=3)
for q in t['water']: d.polygon(P(q['p']),fill=1)
for q in t['pitch']: d.polygon(P(q),fill=1)
ins=Image.new('1',(w,h));ImageDraw.Draw(ins).polygon(P(t['bound']),fill=1);sm=nd.gaussian_filter(H,.6)+1e-4*np.random.default_rng(1).random(H.shape);pk=(sm==nd.maximum_filter(sm,size=3))&(H>4)&(H<45)&np.asarray(ins)&~np.asarray(no)
y,x=np.nonzero(pk);r=np.random.default_rng(2).random(len(y))<min(1,max(330000,min(800000,4400*float(np.asarray(ins).sum())*4/1e6))/max(1,len(y)));y,x=y[r],x[r];g4=T.get('tg',4);out=np.zeros((L//g4,W//g4),bool);u,v=((x*2+1+lx-X0)//g4).astype(int),((y*2+1+lz-Z0)//g4).astype(int);k=(u>=0)&(v>=0)&(u<W//g4)&(v<L//g4);out[v[k],u[k]]=1
Image.fromarray((out*255).astype('u1')).convert('1',dither=0).save(O/'trees.png',optimize=True)
import base64
v,u=np.nonzero(out);q=np.random.default_rng(3).random(len(u))<min(1,60000/max(1,len(u)));t['trees']=base64.b64encode(np.column_stack([u[q],v[q]]).astype('<u2').tobytes()).decode();dump(D/'town.json',t)
print(slug,'squares',len(have),'sharp',len(fine),'trees',int(out.sum()),'photo MB %.1f'%(sum(f.stat().st_size for f in O.glob('*'))/1e6))
