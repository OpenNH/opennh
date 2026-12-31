"""python3 build/origins.py   Where each town's own grid starts, in meters (EPSG:26919) -> site/origins.json. The report button uses it to turn a spot on the map into latitude and longitude."""
import json
from common import ROOT,dump
f=ROOT/'site/origins.json';O=json.loads(f.read_text()) if f.exists() else {}
for g in (ROOT/'site/towns').glob('*/geo.json'):
    if g.parent.name!='salem': q=json.loads(g.read_text());O[g.parent.name]=[q['E0'],q['N0']]
dump(f,dict(sorted(O.items())));print(len(O),'towns')
