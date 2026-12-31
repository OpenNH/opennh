"""python3 build/values_get.py   Statewide public records used by build/values.py -> raw/values/ and raw/zoning/. Safe to run again: finished parts are skipped.
Lots and assessed values: NH GRANIT "NH_Parcels_BEA_Public_View" (data owned by the NH Department of Revenue Administration). Owner names and mailing addresses are never requested.
Zoning: New Hampshire Zoning Atlas, Saint Anselm College."""
import gzip,json,sys,time,urllib.parse,urllib.request
from concurrent.futures import ThreadPoolExecutor
from common import ROOT,safe
B='https://services9.arcgis.com/wnvDDrXX8EouLkZP/arcgis/rest/services/NH_Parcels_BEA_Public_View/FeatureServer/0'
Z='https://services1.arcgis.com/aguSsLS841Hp3EC4/arcgis/rest/services/NH_Zoning_Atlas_Full_Districts/FeatureServer/0'
F='OBJECTID,ParcelOID,PID,Town,StreetAddress,SLUC,CurrentLandUse,LandUseCode,LandArea,StructureAreaGross,StructureAreaNet,StructureType1,YearBuiltActual,IsStateOwned,TaxTotal,TaxTotalChange'
def ask(u,**p):
    for k in range(6):
        try:
            d=json.loads(urllib.request.urlopen(urllib.request.Request(u+'/query',data=urllib.parse.urlencode({'f':'json','outSR':26919,**p}).encode(),headers={'User-Agent':'map-builder/1.0'}),timeout=180).read())
            if 'error' not in d: return d
            e=d['error']
        except Exception as x: e=x
        time.sleep(2+3*k)
    raise SystemExit(f'{u}: {e}')
def pull(u,name,fields,step,geo,workers):
    n=ask(u,where='1=1',returnCountOnly='true')['count'];ids=sorted(ask(u,where='1=1',returnIdsOnly='true')['objectIds']);assert len(ids)==n,(len(ids),n);T=time.time()
    def part(i):
        f=ROOT/f'raw/{name}/{i:06d}.json.gz'
        if f.exists(): return len(json.loads(gzip.decompress(f.read_bytes())))
        q=ids[i:i+step];r=ask(u,objectIds=','.join(map(str,q)),outFields=fields,returnGeometry='true',**geo)['features'];assert len(r)==len(q),(i,len(r),len(q))
        safe(f).write_bytes(gzip.compress(json.dumps(r,separators=(',',':')).encode(),4));return len(r)
    with ThreadPoolExecutor(workers) as ex: got=sum(ex.map(part,range(0,n,step)))
    assert got==n,(got,n);print(f'{name}: {got} of {n}, {time.time()-T:.0f}s',flush=True)
if 'zoning' in sys.argv or len(sys.argv)==1: pull(Z,'zoning','*',25,{'geometryPrecision':1,'maxAllowableOffset':1},4)
if 'values' in sys.argv or len(sys.argv)==1: pull(B,'values',F,1000,{'geometryPrecision':1,'maxAllowableOffset':1},6)
