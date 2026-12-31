"""python3 build/ponds.py --get      Ponds and small reservoirs for the whole state, from the USGS National Hydrography Dataset and the US Fish and Wildlife Service wetlands inventory -> raw/ponds.json (once)
python3 build/ponds.py <slug> ...   Adds them, and the buildings from small.py, to towns that are already built, and redraws only the photo squares they touch.
town.py calls more() itself, so a full rebuild gives the same ponds."""
import json,sys,urllib.parse,urllib.request,time,subprocess
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from common import ROOT,safe,dump
SRC=[('https://hydro.nationalmap.gov/arcgis/rest/services/nhd/MapServer/12/query','FTYPE IN (390,436)'),   # USGS: 390 lake or pond, 436 reservoir; 466 is swamp and stays out
     ('https://nhgeodata.unh.edu/nhgeodata/rest/services/IWR/WaterResources/MapServer/26/query',"WETLAND_TY='Freshwater Pond'")]   # US Fish and Wildlife Service wetlands inventory, open water only, from NH GRANIT
F=ROOT/'raw/ponds.json';LEAST=120   # square metres, about 1,300 square feet
def get():
    a=[g for u,w in SRC for g in one_source(u,w)];dump(F,a);print(len(a),'ponds')
def one_source(U,W):
    def q(**p):
        for k in range(5):
            try:
                d=json.loads(urllib.request.urlopen(urllib.request.Request(U,data=urllib.parse.urlencode({'f':'json','outSR':26919,**p}).encode(),headers={'User-Agent':'map-builder/1.0'}),timeout=90).read())
                if 'error' not in d: return d
            except Exception as e: d=e
            time.sleep(3*(k+1))
        raise SystemExit(str(d)[:200])
    w=dict(where=W,geometry='-72.6,42.65,-70.55,45.35',geometryType='esriGeometryEnvelope',inSR=4326)
    ids=sorted(q(returnIdsOnly='true',**w)['objectIds']);n=q(returnCountOnly='true',**w)['count'];assert n==len(ids),(n,len(ids));B=[ids[i:i+500] for i in range(0,n,500)]
    with ThreadPoolExecutor(4) as ex: got=[x for a in ex.map(lambda b:q(objectIds=','.join(map(str,b)),geometryPrecision=1)['features'],B) for x in a]
    assert len(got)==n,(len(got),n);print(U[8:40],n);return [x['geometry']['rings'] for x in got if x.get('geometry')]
def looks_wet(slug,E0,N0,k,tall):
    """Does the 2023 air photo show water here today? Open water is dark; lily pads and muddy water are grey. Grass, shrubs and woods are neither."""
    from PIL import Image,ImageDraw
    m=json.loads((ROOT/f'raw/{slug}/naip/done').read_text());S=m['S'];ox,oz=m['x0']-E0,N0-m['y1'];a,b,c,d=[int(v) for v in k.bounds];w,h=c-a+2,d-b+2;f=min(1,(4e6/(w*h))**.5);im=Image.new('RGB',(max(1,int(w*f)),max(1,int(h*f))));seen=False
    for i in range(int((a-ox)//S),int((c-ox)//S)+1):
        for j in range(int((b-oz)//S),int((d-oz)//S)+1):
            p=ROOT/f'raw/{slug}/naip/{i}_{j}.jpg'
            if p.exists(): seen=True;n=round(S*f);im.paste(Image.open(p).convert('RGB').resize((n,n),Image.BILINEAR),(round((ox+i*S-a)*f),round((oz+j*S-b)*f)))
    q=Image.new('1',im.size);ImageDraw.Draw(q).polygon([((x-a)*f,(y-b)*f) for x,y in k.exterior.coords],fill=1);M=np.asarray(q);v=np.asarray(im).astype('f4')[M]
    if not seen or len(v)<20: return False
    y,x=np.nonzero(M);t=np.mean(tall(x/f+a,y/f+b)>2.5);L=v.mean(1)+1;dark=np.mean(L<71);green=np.median((v[:,1]-(v[:,0]+v[:,2])/2)/L);warm=np.median((v[:,0]-v[:,2])/L)
    return bool(dark>=.6 or t<=.25 and (dark>=.3 or green<.155 and warm<.165 or dark>=.18 and k.area<1500 and t<.05))
def more(TOWN,L,rings,have,roads,blds,tall,ground,wet):
    """Federal ponds we do not have yet, as polygons on the town's own grid. have, roads (with widths) and blds are what is already drawn; tall(x,z) is the laser height of whatever stands there; ground(x,z) the bare earth."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    from shapely.strtree import STRtree
    X0,Z0,X1,Z1=TOWN.bounds;C=[]
    for r in json.loads(F.read_text()):
        if len(r[0])<4: continue
        a,b=L_(L,r[0][0])
        if X0-6000<a<X1+6000 and Z0-6000<b<Z1+6000: C.append(L(rings({'rings':r})) if rings({'rings':r}).geom_type=='Polygon' else Polygon())
    H=STRtree(have) if have else None;R=STRtree(roads) if roads else None;K=STRtree(blds) if blds else None;near=lambda t,g:[t.geometries[int(i)] for i in t.query(g)] if t else [];out=[];why={}
    for g in sorted((c for c in C if not c.is_empty),key=lambda g:-g.area):
        i=g.intersection(TOWN)
        for k in getattr(i,'geoms',[i]):
            def no(w): why[w]=why.get(w,0)+1
            if k.geom_type!='Polygon' or k.area<LEAST: continue
            if any(k.distance(h)<8 for h in near(H,k.buffer(8))) or any(k.distance(h)<4 for h in out if k.distance(h)<4): no('already there');continue
            nb=near(K,k)
            if sum(k.intersection(b).area for b in nb)>.02*k.area+5 or any(k.contains(b.representative_point()) for b in nb): no('a building stands there');continue
            rd=unary_union([q for q in near(R,k)])
            if not rd.is_empty: k=max(getattr(k.difference(rd),'geoms',[k.difference(rd)]),key=lambda p:p.area)
            if k.geom_type!='Polygon' or k.area<LEAST: no('mostly road');continue
            s=max(2.,(k.area/900)**.5);x,z=[v.ravel() for v in np.meshgrid(np.arange(k.bounds[0]+s/2,k.bounds[2],s),np.arange(k.bounds[1]+s/2,k.bounds[3],s))];import shapely;m=shapely.contains_xy(k,x,z);x,z=x[m],z[m]
            if len(x)<8: no('sliver');continue
            if np.mean(tall(x,z)>2.5)>.4: no('trees grow there');continue
            e=ground(x,z)
            if np.percentile(e,85)-np.percentile(e,15)>1.6: no('on a slope');continue
            if not wet(k): no('no water in the photo');continue
            out.append(k)
    return out,why
def L_(L,p):
    from shapely.geometry import Polygon
    q=L(Polygon([(p[0],p[1]),(p[0]+1,p[1]),(p[0],p[1]+1)]));return q.centroid.x,q.centroid.y
if __name__=='__main__':
    if '--get' in sys.argv: get();sys.exit()
    def one(s):
        D=ROOT/'site/towns'/s;t0=time.time();log=open(safe(ROOT/f'raw/logs/{s}.log'),'a');old=json.loads((D/'town.json').read_text())['water'];bk=lambda:{json.dumps(b[4]):b for b in json.loads((D/'buildings.json').read_text())};b0=bk();run=lambda n,*a:subprocess.run([sys.executable,str(ROOT/f'build/{n}.py'),s,*a],stdout=log,stderr=subprocess.STDOUT,check=True)
        try:
            run('town');b1=bk();run('roads');new=json.loads((D/'town.json').read_text())['water'];key=lambda w:json.dumps(w['p']);o,n_={key(w) for w in old},{key(w) for w in new};ad=[w for w in new if key(w) not in o];gone=[w for w in old if key(w) not in n_];B=json.loads((D/'ground/tiles.json').read_text());S=B['s'];hit=set()
            for w in ad+gone:
                x,z=w['p'][::2],w['p'][1::2]
                for i in range(int((min(x)-70-B['x0'])//S),int((max(x)+70-B['x0'])//S)+1):
                    for j in range(int((min(z)-70-B['z0'])//S),int((max(z)+70-B['z0'])//S)+1): hit.add(f'{i}_{j}')
            nb=[b for k,b in b1.items() if k not in b0]+[b for k,b in b0.items() if k not in b1]
            for b in nb:
                f=b[4];x,z=([q[0] for q in f],[q[1] for q in f]) if isinstance(f[0],list) else (f[::2],f[1::2])
                for i in range(int((min(x)-30-B['x0'])//S),int((max(x)+30-B['x0'])//S)+1):
                    for j in range(int((min(z)-30-B['z0'])//S),int((max(z)+30-B['z0'])//S)+1): hit.add(f'{i}_{j}')
            run('ground','--only='+','.join(sorted(hit) or ['none']));h=sorted(hit&set(B['have']))
            if h: run('surface',*h)
            print(f"{s}: {len(ad)} more ponds, {len(b1)-len(b0)} more buildings, {len(h)} of {len(B['have'])} squares redrawn, {time.time()-t0:.0f}s",flush=True);return s,[len(ad),len(b1)-len(b0)],''
        except Exception as e: print('FAILED',s,e,flush=True);return s,[0,0],str(e)[:90]
    A=[a for a in sys.argv[1:] if a[:2]!='--'] or json.loads((ROOT/'site/towns/index.json').read_text())
    z=lambda s:(ROOT/f'raw/{s}/tall.npz').stat().st_size;A=sorted(A,key=lambda s:-z(s));B=[s for s in A if z(s)>9e7];r=[]
    for n,q in((2,B),(5,[s for s in A if s not in B])):
        with ThreadPoolExecutor(n) as ex: r+=list(ex.map(one,q))
    dump(ROOT/'raw/added.json',{s:n for s,n,_ in r})
    print('finished',len(A),'towns,',sum(n[0] for _,n,_ in r),'more ponds,',sum(n[1] for _,n,_ in r),'more buildings, failed',[s for s,_,e in r if e])
