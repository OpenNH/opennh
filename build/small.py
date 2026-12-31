"""python3 build/small.py --get [slug ...]   Building outlines from Microsoft's open US building map (ODbL), for what the federal file leaves out -> raw/<slug>/ms.json
node build/osm_state.mjs --buildings    The same from OpenStreetMap (ODbL) -> raw/osm_nh/t/<slug>.bld.json
town.py calls more() to add the ones that are missing. OpenStreetMap outlines were drawn by people and are mostly right; Microsoft's were found by a computer, so something must also stand there."""
import json,sys,time,urllib.parse,urllib.request
from concurrent.futures import ThreadPoolExecutor
from common import ROOT,dump
U='https://services.arcgis.com/P3ePLMYs2RVChkJx/arcgis/rest/services/MSBFP2/FeatureServer/0/query'
def q(**p):
    for k in range(5):
        try:
            d=json.loads(urllib.request.urlopen(urllib.request.Request(U,data=urllib.parse.urlencode({'f':'json','outSR':26919,**p}).encode(),headers={'User-Agent':'map-builder/1.0'}),timeout=90).read())
            if 'error' not in d: return d
        except Exception as e: d=e
        time.sleep(3*(k+1))
    raise RuntimeError(str(d)[:200])
def get(s):
    f=ROOT/f'raw/{s}/ms.json'
    if f.exists(): return s,len(json.loads(f.read_text()))
    R=json.loads((ROOT/f'raw/{s}/bound.json').read_text())[0]['geometry']['rings'];xs=[p[0] for r in R for p in r];ys=[p[1] for r in R for p in r]
    w=dict(where='1=1',geometry=f'{min(xs)},{min(ys)},{max(xs)},{max(ys)}',geometryType='esriGeometryEnvelope',inSR=26919);ids=sorted(q(returnIdsOnly='true',**w).get('objectIds') or []);n=q(returnCountOnly='true',**w)['count'];assert n==len(ids),(s,n,len(ids));got=[]
    for i in range(0,n,1000): got+=q(objectIds=','.join(map(str,ids[i:i+1000])),outFields='',geometryPrecision=2)['features']
    assert len(got)==n,(s,len(got),n);dump(f,[x['geometry']['rings'][0] for x in got if x.get('geometry')]);return s,n
def more(TOWN,L,line,slug,have,roads,water,tall,photo):
    """Buildings the federal file does not have, as polygons on the town's own grid. have, roads (with widths) and water are what is already drawn; tall(x,z) is the laser height of what stands there; photo(x,z) the 2023 air photo color."""
    import numpy as np,shapely
    from shapely.geometry import Polygon
    from shapely.strtree import STRtree
    C=[];why={}
    for q in json.loads((ROOT/f'raw/osm_nh/t/{slug}.bld.json').read_text()):
        if q[0] not in('construction','ruins','collapsed','tent','container','roof','carport'): C.append(('osm',line(q[1:])))
    for r in json.loads((ROOT/f'raw/{slug}/ms.json').read_text()):
        if len(r)>3: C.append(('ms',L(Polygon(r))))
    A=[(k,g) for k,g in((k,max(getattr(g.buffer(0),'geoms',[g.buffer(0)]),key=lambda p:p.area)) for k,g in C if not g.is_empty) if g.geom_type=='Polygon' and (8 if k=='osm' else 30)<=g.area<20000 and TOWN.contains(g.representative_point())]
    H=STRtree(have);R=STRtree(roads);W=STRtree(water) if water else None;out=[];cen=[]
    def no(w): why[w]=why.get(w,0)+1
    def same(g,h): return h.distance(g)<1 or h.centroid.distance(g.centroid)<.6*max(g.area,h.area)**.5
    for k,g in A:   # OpenStreetMap first, so its outline is the one kept when both have a building
        z=g.buffer(12)
        if any(same(g,have[int(i)]) for i in H.query(z)): continue
        if any(same(g,h) for h in cen if abs(h.centroid.x-g.centroid.x)<60 and abs(h.centroid.y-g.centroid.y)<60): continue
        if any(roads[int(i)].intersection(g).area>.25*g.area for i in R.query(g)): no('on a road');continue
        if W and any(water[int(i)].intersection(g).area>.3*g.area for i in W.query(g)): no('in water');continue
        a,b,c,d=g.bounds;x,y=[v.ravel() for v in np.meshgrid(np.linspace(a,c,14),np.linspace(b,d,14))];m=shapely.contains_xy(g,x,y);x,y=x[m],y[m]
        if len(x)<8: no('sliver');continue
        h=tall(x,y);up=float(np.mean(h>1.6));md=float(np.median(h));v=[t for t in(photo(p,q) for p,q in zip(x[::3],y[::3])) if t is not None];lawn=grass=False
        if v: v=np.array(v,'f4');l=v.mean(1)+1;gr=(v[:,1]-(v[:,0]+v[:,2])/2)/l;lawn=np.mean(gr>.1)>.85 and np.median(l)>112 and np.median(gr)>.14;grass=np.median(gr)>=.28
        if grass: no('grass or treetops');continue
        if lawn and (md<4.5 if k=='ms' else up<.4): no(k+' lawn');continue
        if k=='ms' and up<.4: no('nothing stands there');continue
        if k=='ms' and md>9 and g.area>200: no('woods');continue
        out.append(g);cen.append(g)
        why[k+' added']=why.get(k+' added',0)+1
    return out,why
if __name__=='__main__':
    A=[a for a in sys.argv[1:] if a[:2]!='--'] or json.loads((ROOT/'site/towns/index.json').read_text());t=time.time()
    with ThreadPoolExecutor(4) as ex: r=list(ex.map(get,A))
    print('finished',len(r),'towns',sum(n for _,n in r),'outlines',f'{time.time()-t:.0f}s')
