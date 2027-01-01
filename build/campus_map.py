"""python3 build/campus_map.py   Run once, from the project folder, on towns as town.py built them and before campus.py. Finds the buildings on each campus in raw/campus/osm.json (campus areas under "camp", buildings under "B", each with id, tags t and rings g in longitude and latitude, from OpenStreetMap) and matches them to the buildings already on the map."""
import json,math,re,sys,collections,numpy as np,pyproj
from shapely.geometry import *
from shapely.ops import polygonize,unary_union
from shapely.strtree import STRtree
W=pyproj.Transformer.from_crs(4326,26919,always_xy=True)
d=json.load(open('raw/campus/osm.json'))
def poly(e):
    try:
        rings=[LineString([W.transform(*q) for q in g]) for g in e['g'] if len(g)>1];return unary_union(list(polygonize(unary_union(rings)))).buffer(0)
    except Exception: return Polygon()
camps=[(c['t'].get('name') or c['id'],poly(c),c) for c in d['camp']]
B=[(b,None) for b in d['B'] if 'building' in b['t']]
want=re.compile('^(university|college|dormitory)$')
import glob
names=collections.defaultdict(list)
bx=[(n,g) for n,g,_ in camps if not g.is_empty]
# quick reject by first point
O=[]
hull=[(g.bounds,g,n) for n,g in bx]
for b,_ in B:
    x,y=W.transform(*b['g'][0][0]) if b['g'] else (0,0);inn=[n for (a,c,e,f),g,n in hull if a-50<x<e+50 and c-50<y<f+50]
    if not inn and not want.match(b['t']['building']): continue
    p=poly(b)
    if p.is_empty: continue
    nm=next((n for _,g,n in hull if g.contains(p.representative_point())),None)
    if nm is None and not want.match(b['t']['building']): continue
    O.append(dict(id=b['id'],t=b['t'],camp=nm,g=p))
print(len(O),'osm buildings',collections.Counter(o['camp'] for o in O if o['camp'] is None));print([ (o['t'].get('name'),o['id'],round(o['g'].centroid.x),round(o['g'].centroid.y)) for o in O if o['camp'] is None][:80])
import pickle;pickle.dump((camps,O),open('raw/campus/osm.pkl','wb'))
import json,pickle,math,collections,glob,numpy as np
from shapely.geometry import *
from shapely.ops import unary_union
from shapely.strtree import STRtree
from shapely.affinity import rotate,translate
def rect(q):
    x,z,a,l,w=q;c,s=math.cos(a),math.sin(a);return Polygon([(x+(i*l*c-j*w*s)/2,z+(i*l*s+j*w*c)/2) for i,j in((1,1),(1,-1),(-1,-1),(-1,1))])
def shape(b):
    f=b[4];return unary_union([rect(q[:5]) for q in f]) if isinstance(f[0],list) else Polygon(list(zip(f[::2],f[1::2]))).buffer(0)
G={}
for f in glob.glob('site/towns/*/geo.json'):
    s=f.split('/')[-2]
    if s=='salem': continue
    G[s]=(json.load(open(f)),s)
used={};M=[]
TB={}
for s,(g,_) in G.items():
    t=json.load(open(f'site/towns/{s}/town.json'))['bound'];TB[s]=Polygon([(x+g['E0'],g['N0']-z) for x,z in zip(t[::2],t[1::2])]).buffer(0)
for o in O:
    p=o['g'].representative_point();o['s']=next((s for s,b in TB.items() if b.contains(p)),None)
for s in sorted({o['s'] for o in O if o['s']}):
    g=G[s][0];B=json.load(open(f'site/towns/{s}/buildings.json'));S=[shape(b) for b in B];T=STRtree(S);rev=collections.defaultdict(list)
    for o in O:
        if o['s']!=s: continue
        o['l']=Polygon();q=o['g'];o['l']=unary_union([Polygon([(x-g['E0'],g['N0']-y) for x,y in pg.exterior.coords],[[(x-g['E0'],g['N0']-y) for x,y in h.coords] for h in pg.interiors]) for pg in (q.geoms if hasattr(q,'geoms') else [q])])
        hit=[(int(i),S[int(i)].intersection(o['l']).area) for i in T.query(o['l'])];hit=[(i,a) for i,a in hit if a>.25*min(S[i].area,o['l'].area)];o['m']=[i for i,_ in sorted(hit,key=lambda q:-q[1])];o['iou']=(hit and max(a/S[i].union(o['l']).area for i,a in hit)) or 0
        for i in o['m']: rev[i].append(o['t'].get('name') or o['id'])
    big=[o for o in O if o['s']==s];miss=[(o['t'].get('name') or o['id'],round(o['l'].area)) for o in big if not o['m'] and o['l'].area>60]
    print(s,len(big),'missing',miss[:12],'| merged',[v for v in rev.values() if len(v)>1][:8],'| poor',[(o['t'].get('name') or o['id'],round(o['iou'],2)) for o in big if o['m'] and o['iou']<.55 and o['l'].area>300][:12])
pickle.dump([{k:v for k,v in o.items() if k!='g'} for o in O if o['s']],open('raw/campus/match.pkl','wb'))
c=collections.Counter((o['s'],o['camp']) for o in O);print(c)
