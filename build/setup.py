"""python3 build/setup.py   Run once before building any town. Gets the statewide files into raw/: town outlines, tax table, ponds and the OpenStreetMap file for New Hampshire (about 75 MB). Safe to run again: it skips what is already there."""
import json,shutil,subprocess,sys,urllib.request
import pyproj
from common import ROOT,safe,dump
PBF='https://download.geofabrik.de/north-america/us/new-hampshire/new-hampshire-latest.osm.pbf'
def run(*a): print('>',*a,flush=True);subprocess.run([str(x) for x in a],check=True,cwd=ROOT)
run(sys.executable,ROOT/'build/state.py')
S={q['n']:q['s'] for q in json.loads((ROOT/'site/state.json').read_text()) if q.get('s')};N={json.loads(p.read_text())['name']:p.stem for p in (ROOT/'towns').glob('*.json')}
W=pyproj.Transformer.from_crs(26919,4326,always_xy=True).transform;B={};PAD=1000
for q in json.loads((ROOT/'raw/bounds.json').read_text())['features']:
    s=N.get(q['attributes']['NAME'])
    if not s: continue
    X=[p[0] for r in q['geometry']['rings'] for p in r];Y=[p[1] for r in q['geometry']['rings'] for p in r];c=[W(x,y) for x in(min(X)-PAD,max(X)+PAD) for y in(min(Y)-PAD,max(Y)+PAD)];b=[min(p[1] for p in c),min(p[0] for p in c),max(p[1] for p in c),max(p[0] for p in c)];o=B.get(s)
    B[s]=[min(o[0],b[0]),min(o[1],b[1]),max(o[2],b[2]),max(o[3],b[3])] if o else b
assert set(B)==set(S.values()),set(B)^set(S.values())
dump(ROOT/'raw/osm_nh/boxes.json',B)
if not (ROOT/'raw/ponds.json').exists(): run(sys.executable,ROOT/'build/ponds.py','--get')
f=ROOT/'raw/osm_nh/nh.osm.pbf'
if not f.exists():
    print('downloading',PBF,flush=True);t=safe(str(f)+'.part')
    with urllib.request.urlopen(urllib.request.Request(PBF,headers={'User-Agent':'map-builder/1.0'}),timeout=300) as r,open(t,'wb') as o: shutil.copyfileobj(r,o)
    t.rename(f)
run('node',ROOT/'build/osm_state.mjs');run('node',ROOT/'build/osm_state.mjs','--buildings')
for s in B:   # each town's share of the open map, where the town builder looks for it
    for k in('osm','ways'):
        d=ROOT/f'raw/{s}/{k}.json'
        if '--fresh' in sys.argv or not d.exists(): shutil.copyfile(ROOT/f'raw/osm_nh/t/{s}.{k}.json',safe(d))
print('ready: python3 build/all.py dublin')
