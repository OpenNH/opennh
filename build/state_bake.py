"""python3 build/state_bake.py mosaic | tiles | index [--out=folder]   The whole state on one map, from the finished towns.
mosaic: one photo (4 m) and one height map (20 m) for the state.  tiles: squares at six sizes, 82 km down to 2.56 km.  index: towns, lines and where the sharp 1 m photo squares live.
Every town already sits on the same 20 m grid (NAD83 / UTM 19N), so nothing is moved. Each town writes inside its own line, and past it only where no town is."""
import json,sys,zlib,math,time,base64
import numpy as np
from PIL import Image,ImageDraw
from concurrent.futures import ProcessPoolExecutor
from scipy import ndimage as nd
from common import ROOT,safe,dump
Image.MAX_IMAGE_PIXELS=None
OX,OY=203400,5021000;W4,H4=40960,73600;WH,HH=W4//5,H4//5;CX,CY=285000,4875000;TOP=5;E=2560   # top left corner, sizes of the two mosaics, the map's middle, the finest level and its square in metres
R=ROOT/'raw/nh';OUT=ROOT/next((a[6:] for a in sys.argv if a[:6]=='--out='),'raw/nh/site/nh');T=ROOT/'site/towns';S=json.load(open(ROOT/'site/state.json'));SL=sorted(p.parent.name for p in T.glob('*/town.json'));WOOD=(66,84,46)
mm=lambda n,t,s,m='r+':np.memmap(safe(R/n),dtype=t,mode=m,shape=s)
def rings(s): b=json.load(open(T/s/'town.json'))['bound'];g=json.load(open(T/s/'geo.json'));r=b if isinstance(b[0],list) else [b];return [[(g['E0']+x,g['N0']-z) for x,z in zip(q[::2],q[1::2])] for q in r]
def draw(size,x0,y1,c,polys): im=Image.new('1',size);d=ImageDraw.Draw(im);[d.polygon([((x-x0)/c,(y1-y)/c) for x,y in p],fill=1) for p in polys];return np.asarray(im)
RG=None
def boot():
    global RG
    RG=json.load(open(R/'rings.json'))
def town(s):
    g=json.load(open(T/s/'geo.json'));t=json.load(open(T/s/'town.json'));q=t['terrain'];c=q['c'];x0,y1=g['E0']+q['x0'],g['N0']-q['z0'];k=json.load(open(T/s/'ground/tiles.json'))
    near=[p for o,ps in RG.items() if o!=s for p in ps if min(x for x,_ in p)<x0+q['nx']*c and max(x for x,_ in p)>x0 and min(y for _,y in p)<y1 and max(y for _,y in p)>y1-q['nz']*c]
    # photo
    i0,j0=(x0-OX)//4,(OY-y1)//4;w,h=int(q['nx']*c)//4,int(q['nz']*c)//4;b=Image.open(T/s/'ground/base.webp').convert('RGB').resize((w,h),Image.BICUBIC);a=np.array(b);i0,j0=int(i0),int(j0);D=(T/s/'ground')
    for n in k['have']:
        i,j=map(int,n.split('_'));p=Image.open(D/f'g_{n}.webp').convert('RGB').resize((285,285),Image.BOX);u,v=int(g['E0']+k['x0']-OX)//4+i*285-i0,int(OY-g['N0']+k['z0'])//4+j*285-j0;A=np.asarray(p);y0,x_=max(0,v),max(0,u);B=A[y0-v:,x_-u:][:max(0,h-y0),:max(0,w-x_)];a[y0:y0+B.shape[0],x_:x_+B.shape[1]]=B
    have=np.abs(a.astype('i2')-(74,90,52)).max(2)>7   # the plain green behind the photo is not photo
    mine=draw((w,h),x0,y1,4,RG[s]);free=~draw((w,h),x0,y1,4,near)&have;M=mine|free;I0,J0=max(0,i0),max(0,j0);sl=(slice(J0,min(H4,j0+h)),slice(I0,min(W4,i0+w)));cut=(slice(J0-j0,sl[0].stop-j0),slice(I0-i0,sl[1].stop-i0))
    P=mm('photo.raw','u1',(H4,W4,3));K=mm('have.raw','u1',(H4,W4));m=M[cut];P[sl][m]=a[cut][m];K[sl][m]=1
    # heights, resampled to the 20 m grid
    H=(np.frombuffer(base64.b64decode(q['b64']),'<u2').reshape(q['nz'],q['nx'])/(q.get('q') or 50)-50+g['base']).astype('f4');u0,v0=math.ceil((x0-OX)/20),math.ceil((OY-y1)/20);u1,v1=int((x0+(q['nx']-1)*c-OX)//20),int((OY-y1+(q['nz']-1)*c)//20);u0,v0,u1,v1=max(0,u0),max(0,v0),min(WH,u1),min(HH,v1)
    yy,xx=np.mgrid[v0:v1+1,u0:u1+1];yy,xx=yy[:HH-v0,:WH-u0],xx[:HH-v0,:WH-u0];z=nd.map_coordinates(H,[(OY-yy*20-y1)/-c,(OX+xx*20-x0)/c],order=1,mode='nearest');n,w_=z.shape;X,Y=OX+u0*20,OY-v0*20
    m=draw((w_,n),X-10,Y+10,20,RG[s]);m=m|~draw((w_,n),X-10,Y+10,20,near);Z=mm('height.raw','f4',(HH,WH));Z[v0:v0+n,u0:u0+w_][m]=z[m];return s
def halve(a): return ((a[::2,::2].astype('u2')+a[1::2,::2]+a[::2,1::2]+a[1::2,1::2]+2)//4).astype('u1')
def small(j): mm('photo8.raw','u1',(H4//2,W4//2,3))[j:j+400]=halve(mm('photo.raw','u1',(H4,W4,3),'r')[j*2:j*2+800])
def mosaic():
    t=time.time();dump(R/'rings.json',{s:rings(s) for s in SL})
    for n,y,s in(('photo.raw','u1',(H4,W4,3)),('have.raw','u1',(H4,W4)),('height.raw','f4',(HH,WH)),('photo8.raw','u1',(H4//2,W4//2,3))): mm(n,y,s,'w+')
    with ProcessPoolExecutor(10,initializer=boot) as ex:
        for i,s in enumerate(ex.map(town,SL)):
            if i%40==0: print(i,s,round(time.time()-t),flush=True)
    print('mosaic',round(time.time()-t))
# ---- squares. Level 0 is 82 km wide, level 5 is 2.56 km; each square is 640 px of photo and a grid of heights
def side(L): return E<<(TOP-L)
def exists(L,i,j):
    n=side(L)//4;return bool(ON[j*n//64:(j+1)*n//64,i*n//64:(i+1)*n//64].any())
ON=STATE=None
def boot2():
    global ON,STATE
    ON=np.load(R/'on.npy');STATE=[[(x*10,y*10) for x,y in zip(r[::2],r[1::2])] for q in S for r in q['p']]
def finish(a,have,L,i,j):   # plain woods where there is no photo; outside New Hampshire the picture is see-through, and the page paints that one plain color
    n=side(L);x0,y1=OX+i*n,OY-j*n;c=n/640;polys=[p for p in STATE if min(x for x,_ in p)<x0+n and max(x for x,_ in p)>x0 and min(y for _,y in p)<y1 and max(y for _,y in p)>y1-n];m=draw((640,640),x0,y1,c,polys)
    f=a.astype('f4')
    if have is not None: k=have[...,None];f=f*k+np.array(WOOD,'f4')*(1-k)
    if not m.all(): f=np.dstack([f,nd.gaussian_filter(m.astype('f4'),.7)*255])
    return Image.fromarray(f.clip(0,255).astype('u1'))
def crop(M,y,x,h,w,fill=0):
    o=np.full((h,w)+M.shape[2:],fill,M.dtype);a=M[y:y+h,x:x+w];o[:a.shape[0],:a.shape[1]]=a;return o
def square(q):
    L,i,j=q;n=side(L);d=OUT/str(L);f=d/f'{i}_{j}'
    if L==5: a=crop(mm('photo.raw','u1',(H4,W4,3),'r'),j*640,i*640,640,640);h=crop(mm('have.raw','u1',(H4,W4),'r'),j*640,i*640,640,640).astype('f4')
    else:
        k=2**(4-L);P=mm('photo8.raw','u1',(H4//2,W4//2,3),'r');m=640*k;A=crop(P,j*m,i*m,m,m);K=(crop(mm('have.raw','u1',(H4,W4),'r')[1::2,1::2],j*m,i*m,m,m)).astype('f4');a=np.asarray(Image.fromarray(A).resize((640,640),Image.BOX));h=np.asarray(Image.fromarray(K).resize((640,640),Image.BOX));a=(a/np.maximum(h,.02)[...,None]).clip(0,255)
    finish(a,h,L,i,j).save(safe(d/f'{i}_{j}.webp'),quality=62,method=4)
    g=129 if L==5 else 65;st=(n//20)/(g-1);Z=np.load(R/'height.npy',mmap_mode='r');v=np.clip(j*(n//20)+np.arange(g)*st,0,HH-1).astype(int);u=np.clip(i*(n//20)+np.arange(g)*st,0,WH-1).astype(int);z=Z[v][:,u]
    w=np.round((z+20)*20).clip(0,65535).astype('i4');w[:,1:]-=w[:,:-1].copy();w[1:,0]-=w[:-1,0].copy();safe(d/f'{i}_{j}.bin').write_bytes(zlib.compress(w.astype('<i2').tobytes(),9));return 1
def things(s):   # buildings and trees of one town, by square
    g=json.load(open(T/s/'geo.json'));B=json.load(open(T/s/'buildings.json'));K=json.load(open(T/s/'looks.json'));t=json.load(open(T/s/'town.json'));q=t['terrain'];D={}
    def at(x,z): x,z=g['E0']+x-OX,OY-g['N0']+z;return int(x//E),int(z//E)
    def put(k,w,v): D.setdefault(k,([],[],[]))[w].append(v)
    for b,l in zip(B,K):
        f=b[4]
        if isinstance(f[0],list): x,z=f[0][0],f[0][1]
        else: x,z=sum(f[::2])/(len(f)//2),sum(f[1::2])/(len(f)//2)
        k=at(x,z);dx,dz=g['E0']-OX-k[0]*E-E/2,OY-g['N0']-k[1]*E-E/2;r=lambda v:round(v,1)
        nf=[[r(a[0]+dx),r(a[1]+dz),*a[2:]] for a in f] if isinstance(f[0],list) else [r(v+(dz if n%2 else dx)) for n,v in enumerate(f)];ex=b[5:]
        if ex: ex=[move(ex[0],dx,dz),*ex[1:]]
        put(k,0,[-1,*b[1:4],nf,*ex]);put(k,1,l)
    a=np.asarray(Image.open(T/s/'ground/trees.png').convert('1'));tg=q.get('tg',4);v,u=np.nonzero(a);rg=np.random.default_rng(5);x=g['E0']+q['x0']-OX+(u+rg.random(len(u)))*tg;z=OY-g['N0']+q['z0']+(v+rg.random(len(v)))*tg;I,J=(x//E).astype(int),(z//E).astype(int);key=I*1000+J;o=np.argsort(key);key,x,z=key[o],x[o],z[o];c=np.nonzero(np.diff(key,prepend=-1))[0]
    for n,e in zip(c,[*c[1:],len(key)]):
        k=(int(key[n])//1000,int(key[n])%1000);put(k,2,np.column_stack([x[n:e]-k[0]*E,z[n:e]-k[1]*E]))
    return D
def move(o,dx,dz):   # towers and made shapes carry their own spot on the map; parts of a front wall are measured from the wall and stay
    sh=lambda a:[round(a[0]+dx,1),round(a[1]+dz,1),*a[2:]]
    if 'spire' in o: return {**o,'spire':{**o['spire'],'at':sh(o['spire']['at'])}}
    if 'parts' in o: return o
    return {k:([sh(a) for a in v] if v and isinstance(v[0],list) else sh(v)) if isinstance(v,list) and v else v for k,v in o.items()}
def write(a):
    k,(b,l,t)=a;n=0
    if t: t=np.concatenate(t);n=len(t);t=t[np.random.default_rng(7).permutation(n)[:9000]];t=base64.b64encode((t/E*65535).astype('<u2').tobytes()).decode()
    dump(OUT/'things'/f'{k[0]}_{k[1]}.json',{'b':b,'l':l,'t':t or '','n':n});return len(b)
def tiles():
    t=time.time();Z=mm('height.raw','f4',(HH,WH),'r');K=mm('have.raw','u1',(H4,W4),'r');k=K[2::5,2::5][:HH,:WH].astype(bool)|(np.asarray(Z)!=0)
    st=draw((WH,HH),OX,OY,20,[[(x*10,y*10) for x,y in zip(r[::2],r[1::2])] for q in S for r in q['p']]);f=np.asarray(Z).copy();hole=~k;idx=nd.distance_transform_edt(hole[::4,::4],return_distances=False,return_indices=True);c=f[::4,::4][tuple(idx)];c=np.where(hole[::4,::4],nd.gaussian_filter(c,14),c);big=nd.zoom(c,4,order=1)[:HH,:WH];f[hole]=big[hole];np.save(R/'height.npy',f);np.save(R/'hole.npy',hole&st)
    pad=nd.binary_dilation(st[::16,::16],iterations=5);on=np.zeros((H4//64+1,W4//64),bool);z=nd.zoom(pad.astype('u1'),(on.shape[0]/pad.shape[0],on.shape[1]/pad.shape[1]),order=0)>0;np.save(R/'on.npy',z);print('heights',round(time.time()-t),'km2 without photo or height',round((hole&st).sum()*.0004),flush=True)
    boot2();J=[(L,i,j) for L in range(6) for i in range(W4*4//side(L)) for j in range(-(-H4*4//side(L))) if exists(L,i,j)]
    with ProcessPoolExecutor(10) as ex: list(ex.map(small,range(0,H4//2,400)))
    for L in(0,1,2,3,4,5,'things'): safe(OUT/str(L)/'x')
    print('squares',len(J),round(time.time()-t),flush=True)
    with ProcessPoolExecutor(10,initializer=boot2) as ex: list(ex.map(square,J,chunksize=8))
    print('photos',round(time.time()-t),flush=True);D={}
    with ProcessPoolExecutor(10) as ex:
        for d in ex.map(things,SL):
            for k,v in d.items():
                a=D.setdefault(k,([],[],[]));[a[n].extend(v[n]) for n in range(3)]
        n=sum(ex.map(write,D.items(),chunksize=16))
    dump(R/'squares.json',{'levels':[[f'{i}_{j}' for l,i,j in J if l==L] for L in range(6)],'things':[f'{i}_{j}' for i,j in D]});print('buildings',n,'squares with things',len(D),round(time.time()-t))
def index():
    q=json.load(open(R/'squares.json'));H=np.load(R/'height.npy',mmap_mode='r');O=json.load(open(ROOT/'site/origins.json'));RI=json.load(open(R/'rings.json'));o=[]
    from shapely.geometry import Polygon
    for p in S:
        s=p.get('s');e={'n':p['n'],'c':[p['c'][0]*10-CX,CY-p['c'][1]*10],'p':[[v*10-CX if n%2==0 else CY-v*10 for n,v in enumerate(r)] for r in p['p']]};e['c'].append(round(float(H[min(HH-1,(OY-p['c'][1]*10)//20),min(WH-1,(p['c'][0]*10-OX)//20)])))
        if s: k=json.load(open(T/s/'ground/tiles.json'));g=json.load(open(T/s/'geo.json'));e.update(s=s,o=[g['E0']-CX,CY-g['N0']],g=[g['E0']-CX+k['x0'],CY-g['N0']+k['z0']],h=' '.join(k['have']),b=[[round(v-CX if n%2==0 else CY-v) for n,v in enumerate([c for xy in Polygon(r).simplify(4).exterior.coords[:-1] for c in xy])] for r in RI[s]])
        o.append(e)
    dump(OUT/'index.json',{'x':OX-CX,'z':CY-OY,'e':E,'top':TOP,'levels':[' '.join(l) for l in q['levels']],'things':' '.join(q['things']),'towns':o,**({'hills':json.load(open(R/'hills.json'))} if (R/'hills.json').exists() else {})});print('index KB',(OUT/'index.json').stat().st_size//1000)
if __name__=='__main__': [dict(mosaic=mosaic,tiles=tiles,index=index)[a]() for a in sys.argv[1:] if a[0]!='-']
