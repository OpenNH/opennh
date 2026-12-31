"""What the ground is made of, cleaned up: pavement, woods floor, water, and lawn for everything else.
Reads the sharp photo tiles already in site/data/ground plus the Town's outlines. Writes s_I_J.webp beside them (2 m, three distance maps: red pavement, green woods, blue water; 128 is the edge, 16 steps to the metre) and stalls.json (parking rows).
Run from the project folder: python3 build/build_surface.py [I_J ...]   (names limit what is written, for a quick look)"""
import json,math,sys,subprocess,tempfile,pathlib
import numpy as np
from PIL import Image,ImageDraw
from scipy import ndimage as nd
from concurrent.futures import ThreadPoolExecutor
from common import ROOT,safe
D=ROOT/'site/towns'/sys.argv[1];LT=np.load(ROOT/'raw'/sys.argv[1]/'tall.npz');GEO=json.load(open(D/'geo.json'));LX,LZ=float(LT['x0'])-GEO['E0'],GEO['N0']-float(LT['y1']);LZT=LT['z']
def laser(ox,oz,n):
    a,b=int((ox-LX)//2),int((oz-LZ)//2);q=np.zeros((n//2+1,n//2+1),bool);h,w=LZT.shape;y0,x0=max(0,b),max(0,a);c=LZT[y0:max(0,min(h,b+n//2+1)),x0:max(0,min(w,a+n//2+1))]>300;q[y0-b:y0-b+c.shape[0],x0-a:x0-a+c.shape[1]]=c;return q.repeat(2,0).repeat(2,1)[:n,:n]
O=D/'ground';J=lambda n:json.load(open(D/n));t,net,B,rd,box=J('town.json'),J('net.json'),J('buildings.json'),J('roads.json'),J('ground/tiles.json')
X0,Z0,S=box['x0'],box['z0'],box['s'];only=sys.argv[2:];have=[tuple(map(int,k.split('_'))) for k in box['have']];M=60
P=lambda p,ox,oz,k=1:[((x*k-ox),(z*k-oz)) for x,z in zip(p[::2],p[1::2])]
def tile(i,j):
    try: return Image.open(O/f'g_{i}_{j}.webp').convert('RGB')
    except FileNotFoundError: return None
def prune(m,n): # keep only pieces of at least n square metres
    l,c=nd.label(m);s=np.bincount(l.ravel(),minlength=c+1);k=s>=n;k[0]=False;return k[l]
def sdf(m): return nd.distance_transform_edt(m)-nd.distance_transform_edt(~m)
def one(ij):
    i,j=ij;ox,oz=X0+i*S-M,Z0+j*S-M;n=S+2*M;im=Image.new('RGB',(n,n),(70,86,48))
    for a in(-1,0,1):
        for b in(-1,0,1):
            q=tile(i+a,j+b)
            if q: im.paste(q,(M+a*S,M+b*S))
    a=np.asarray(im).astype(np.float32)/255;a=np.where(a<.04045,a/12.92,((a+.055)/1.055)**2.4)
    f=lambda s:nd.gaussian_filter(a,(s,s,0));p=f(1.3);L=p@np.array([.3,.59,.11],np.float32)+1e-3;rel=(p[...,1]-.5*(p[...,0]+p[...,2]))/L;dry=(p[...,0]-p[...,2])/L
    def draw(fn): q=Image.new('1',(n,n));fn(ImageDraw.Draw(q));return np.asarray(q).copy()
    def roofs(d):
        for b in B:
            f=b[4]
            if isinstance(f[0],list):
                if not(ox-60<f[0][0]<ox+n+60 and oz-60<f[0][1]<oz+n+60): continue
                for x,z,an,l,w in f:
                    c,s,l,w=math.cos(an),math.sin(an),l/2+2.4,w/2+2.4;d.polygon([(x+u*c-v*s-ox,z+u*s+v*c-oz) for u,v in((l,w),(l,-w),(-l,-w),(-l,w))],fill=1)
            elif ox-400<f[0]<ox+n+400 and oz-400<f[1]<oz+n+400: d.polygon(P(f,ox,oz),fill=1);d.line(P(f+f[:2],ox,oz),fill=1,width=5)
    roof=draw(roofs);road=draw(lambda d:[d.line(P(e['p'],ox,oz),fill=1,width=int(e['w']*.3048+3)) for e in net['edges']])
    lot=draw(lambda d:[d.polygon(P(q,ox,oz),fill=1) for q in t['lot']]);wet=draw(lambda d:[d.polygon(P(w['p'],ox,oz),fill=1) for w in t['water']+t.get('far',[])])
    drive=draw(lambda d:[d.line(P(r[1:],ox,oz,.1),fill=1,width=max(3,round(r[0]/10))) for r in rd['drives']])
    wet=nd.binary_closing(np.pad(wet,12),iterations=8)[12:-12,12:-12];pic=(p[...,2]-p[...,0])/L;water=wet|prune(nd.binary_opening((pic>.7)&(L<.1),iterations=2),1500)
    dark=L<.055;shade=(L<.115)&(rel<.21);green=rel>.21+.05*(L>.35);up=laser(ox,oz,n)&~roof;tree=(up&(rel>.02))|(dark&up)
    wood=nd.binary_opening(nd.binary_closing(tree,iterations=2),iterations=5);wood=prune(nd.binary_dilation(wood,iterations=3)&nd.binary_closing(tree,iterations=2)|wood,900)&~lot;wood=~prune(~wood,260)&~lot
    # nothing can be read where a roof, a road, a lone tree or its shadow covers the ground: take the nearest thing that can
    blind=(roof|road|tree|shade)&~wood;hard=~green&~wood;k=nd.distance_transform_edt(blind,return_distances=False,return_indices=True);hard=hard[tuple(k)];hard=nd.gaussian_filter(hard.astype(np.float32),1.5)>.5
    hard=nd.binary_closing(nd.binary_opening(hard,iterations=1),iterations=2);green2=prune(~hard&lot,45);hard=(hard|(lot&~green2));l,c=nd.label(hard);sz=np.bincount(l.ravel(),minlength=c+1);# a small piece beside a house is a driveway if it reaches the street; if not, it is the photo's leaning roof
    out_=np.bincount(l[~roof],minlength=c+1);k=(sz>=300)&(out_>=150);w=np.unique(l[nd.binary_dilation(road,iterations=4)&hard]);r=nd.distance_transform_edt(~road);far_=nd.maximum(r,l,np.arange(c+1));k[w]|=(out_[w]>=24)&(far_[w]>=8);k[0]=False;hard=k[l];hard=~prune(~hard,60)
    hard=(hard|drive)&~water;wood&=~hard&~water;out=[]
    for m in(hard,wood,water): s=nd.gaussian_filter(sdf(m),.8)[M:-M,M:-M];s=(s[::2,::2]+s[1::2,::2]+s[::2,1::2]+s[1::2,1::2])/4;out.append((np.clip(np.round(s*2)*8+128,0,255)).astype(np.uint8))
    if not only or f'{i}_{j}' in only:
        g=tempfile.mktemp('.png');Image.fromarray(np.dstack(out)).save(g,compress_level=1);subprocess.run(['cwebp','-quiet','-lossless','-exact','-z','8',g,'-o',str(O/f's_{i}_{j}.webp')],check=True);pathlib.Path(g).unlink()
    return ij,hard[M:-M,M:-M]&~road[M:-M,M:-M]&~roof[M:-M,M:-M]&~drive[M:-M,M:-M],[float(m[M:-M,M:-M].mean()) for m in(hard,wood,water)]
W=[q for q in have if not only or f'{q[0]}_{q[1]}' in only];free={};tot=[]
with ThreadPoolExecutor(6) as ex:
    for ij,h,m in ex.map(one,W): free[ij]=h;tot.append(m)
# parking rows: two rows of stalls facing each driving aisle, turned to the lot's longest side, only where the ground is open pavement
def ok(x,z):
    i,j=int((x-X0)//S),int((z-Z0)//S);h=free.get((i,j));return h is not None and h[min(S-1,int(z-Z0-j*S)),min(S-1,int(x-X0-i*S))]
rows=[];N=0;seg=[]
for q in rd['drives']:
    v=[(x/10,z/10) for x,z in zip(q[1::2],q[2::2])];seg+=[((a[0]+b[0])/2,(a[1]+b[1])/2,math.atan2(b[1]-a[1],b[0]-a[0])%math.pi,math.dist(a,b)) for a,b in zip(v,v[1:]) if math.dist(a,b)>6]
def lay(v,an):
    c,s=math.cos(an),math.sin(an);uv=[(x*c+z*s,-x*s+z*c) for x,z in v];u0,u1=min(a for a,_ in uv),max(a for a,_ in uv);w0,w1=min(b for _,b in uv),max(b for _,b in uv)
    x0,z0=min(a for a,_ in v),min(b for _,b in v);im=Image.new('1',(int(max(a for a,_ in v)-x0)+3,int(max(b for _,b in v)-z0)+3));ImageDraw.Draw(im).polygon([(a-x0,b-z0) for a,b in v],fill=1);ins=np.asarray(im);nu,nw=int((u1-u0)/2.7),int(w1-w0)
    if nu<4 or nw<5: return []
    # a square metre at a time, then whole stalls: 2.7 m wide, 5 m deep
    g=np.zeros((nw+6,nu),bool)
    for a in range(nu):
        for b in range(nw):
            u,w=u0+(a+.5)*2.7,w0+b+.5;x,z=u*c-w*s,u*s+w*c;k,l=int(z-z0),int(x-x0);g[b,a]=0<=k<ins.shape[0] and 0<=l<ins.shape[1] and ins[k,l] and ok(x,z)
    st=np.stack([g[b:b+5].all(0) for b in range(nw+1)]);best=(0,[])
    for ph in range(18):
        got=[];n=0
        for b in range(nw+1):
            m=(b-ph)%18
            if m not in(0,5): continue   # two rows back to back, then an aisle of about 8 m
            run=0
            for a in range(nu+1):
                if a<nu and st[b,a]: run+=1
                else:
                    if run>3: u,w=u0+(a-run)*2.7,w0+b;got.append([round((u*c-w*s)*10),round((u*s+w*c)*10),round(an*1000),run]);n+=run
                    run=0
        if n>best[0]: best=(n,got)
    return best
for q in t['lot']:
    v=list(zip(q[::2],q[1::2]));x0,x1,z0,z1=min(a for a,_ in v),max(a for a,_ in v),min(b for _,b in v),max(b for _,b in v);h={}
    for x,z,a,l in seg:
        if x0<x<x1 and z0<z<z1: h[round(a/.1)%31]=h.get(round(a/.1)%31,0)+l
    e=max(zip(v,v[1:]+v[:1]),key=lambda e:math.dist(*e));tries={math.atan2(e[1][1]-e[0][1],e[1][0]-e[0][0])%math.pi}
    for k in sorted(h,key=h.get)[-2:]: z=[(a,l) for x,y,a,l in seg if x0<x<x1 and z0<y<z1 and round(a/.1)%31==k];tries.add(sum(a*l for a,l in z)/sum(l for _,l in z))
    b=max((lay(v,a) or (0,[]) for a in tries),key=lambda b:b[0]);N+=b[0];rows+=b[1]
if not only: json.dump(rows,open(safe(D/'stalls.json'),'w'),separators=(',',':'))
print('paved, woods, water %',[round(100*float(np.mean([m[k] for m in tot]))) for k in range(3)]);print('stalls',N,'rows',len(rows),'surface KB',sum(f.stat().st_size for f in O.glob('s_*'))//1024)
