"""All New Hampshire towns: outlines (NH GRANIT) joined to the state's 2025 tax rate table -> site/state.json, and each town's tax facts -> site/towns/<slug>/tax.json. Prints every name that does not join."""
import json,re,urllib.parse,urllib.request,math,collections
import pyproj
from shapely.geometry import Polygon
from shapely.ops import unary_union
import shapely
from common import ROOT,safe,dump
rows={};num=lambda s:float(s.replace('$','').replace(',',''))
for l in (ROOT/'build/tax_2025.txt').read_text().splitlines():
    m=re.match(r"\s*(.+?)\s{2,}(\d+/\d+/\d+)\s+(.*)$",l)
    if not m: 
        if re.search(r'\d{2},\d{3}',l): print('unread line:',l[:120])
        continue
    v=[num(x) for x in re.findall(r'\$?\s*(-?[\d,]*\.?\d+)',m[3])]
    if len(v)!=8: print('odd row',m[1],len(v),l[:150]);continue
    n=re.sub(r'\s*\([A-Z]\)\s*$','',m[1]).strip();rows[n]=dict(date=m[2],v=v[0],vu=v[1],town=v[2],county=v[3],state=v[4],school=v[5],total=v[6],levy=v[7],un='(U)' in m[1])
bad=[n for n,r in rows.items() if abs(r['town']+r['county']+r['state']+r['school']-r['total'])>.011];print('towns in the tax table',len(rows),'parts do not add up:',bad)
gap=[(n,(r['vu']*(r['town']+r['county']+r['school'])+r['v']*r['state'])/1000/r['levy']-1) for n,r in rows.items() if r['levy']>1e5];g=sorted(x for _,x in gap);print('rates times value against tax committed: middle %+.2f%%, range %+.1f%% to %+.1f%%'%(100*g[len(g)//2],100*g[0],100*g[-1]),[(n,round(100*x,1)) for n,x in gap if abs(x)>.03][:14])
f=ROOT/'raw/bounds.json'
if not f.exists():
    u='https://nhgeodata.unh.edu/nhgeodata/rest/services/Topical/CV_AdministrativeAndPoliticalBoundaries/MapServer/0/query?'+urllib.parse.urlencode({'f':'json','where':'1=1','outFields':'NAME,FIPS,COUNTY','outSR':26919,'maxAllowableOffset':40,'geometryPrecision':0});dump(f,json.loads(urllib.request.urlopen(u,timeout=90).read()))
B=json.loads(f.read_text());print('outlines',len(B['features']),'more' if B.get('exceededTransferLimit') else 'complete')
key=lambda s:re.sub(r'[^a-z]','',s.lower().replace('&','and').replace("'s",'s').replace('township','').replace('purchase','').replace('grant','').replace('location','').replace(' twp','').replace('mt.','mount'))
ALIAS={'Wentworths Location':'Wentworth Location','Atkinson & Gilmanton':'Atkinson & Gilmanton Academy Grant','Thompson & Meserve':"Thompson & Meserve's Purchase"}
K=collections.defaultdict(list);[K[key(n)].append(n) for n in rows];G=collections.defaultdict(list)
for q in B['features']: G[q['attributes']['NAME']].append(q)
CO={1:'Belknap',3:'Carroll',5:'Cheshire',7:'Coos',9:'Grafton',11:'Hillsborough',13:'Merrimack',15:'Rockingham',17:'Strafford',19:'Sullivan'}
def polys(q):
    o=[];h=[]
    for r in q['geometry']['rings']:
        if len(r)<4: continue
        a=sum(p[0]*t[1]-t[0]*p[1] for p,t in zip(r,r[1:]));(o if a<0 else h).append(Polygon(r).buffer(0))
    return unary_union(o).difference(unary_union(h)) if h else unary_union(o)
out=[];used=set();no=[]
SCH=json.loads((ROOT/'build/schools.json').read_text())['shared'];COOP={t:d for d,l in SCH.items() for t in l};bad=[t for t in COOP if t not in G];assert not bad,bad
LOTS={**{n:dict(sea=1) for n in('SEABROOK','HAMPTON','NORTH HAMPTON','RYE','NEW CASTLE')},'HART\'S LOCATION':dict(parcel_name='Harts Location',road_name='Harts Location'),'HALES LOCATION':dict(cama_name='HalesLocation')};EMPTY={'ATKINSON & GILMANTON','BEANS GRANT','BEANS PURCHASE','CAMBRIDGE','CHANDLERS PURCHASE','CRAWFORDS PURCHASE','CUTTS GRANT','DIXS GRANT','DIXVILLE','ERVINGS LOCATION','GREENS GRANT','HADLEYS PURCHASE','KILKENNY','LOW & BURBANKS','MARTINS LOCATION','MILLSFIELD','ODELL',"PINKHAM'S GRANT",'SARGENTS PURCHASE','SECOND COLLEGE','SUCCESS','THOMPSON & MESERVE','UNORGANIZED TERRITORY','WENTWORTHS LOCATION'}
slugs={}
for n in G:   # one small settings file per town; only written when missing, so a hand fix is never lost
    if n.upper() in EMPTY: continue
    sl=re.sub(r'[^a-z]+','-',n.lower().replace("'",'')).strip('-');slugs[n]=sl;q=ROOT/'towns'/f'{sl}.json';was=json.loads(q.read_text()) if q.exists() else None;C=dict(was or {'slug':sl,'name':n})
    C|=LOTS.get(n.upper(),{});C.pop('coop',0);C.pop('coop_src',0);C|=({'coop':COOP[n]} if n in COOP else {});C==was or dump(q,C)
print('towns with lot data',len(slugs),'sharing schools',len(COOP))
geo=[(n,unary_union([polys(q) for q in qs]),qs[0]['attributes']) for n,qs in G.items()]
cov=shapely.coverage_simplify([g for _,g,_ in geo],60) if hasattr(shapely,'coverage_simplify') else [g.simplify(45) for _,g,_ in geo]
for (n,_,a),g in zip(geo,cov):
    c=[ALIAS[n]] if n in ALIAS else K.get(key(n),[]);r=rows[c[0]] if c else None
    if c: used.add(c[0])
    else: no.append(n)
    P=[[round(v/10) for p in ring for v in p] for q in getattr(g,'geoms',[g]) for ring in [q.exterior.coords[:-1]]+[i.coords[:-1] for i in q.interiors]];ct=max(getattr(g,'geoms',[g]),key=lambda q:q.area).representative_point()
    out.append({'n':n,'co':CO.get(a['COUNTY'],a['COUNTY']),'c':[round(ct.x/10),round(ct.y/10)],'p':P,**({'t':{k:r[k] for k in('date','v','vu','town','county','state','school','total','levy')}} if r else {}),**({'s':slugs[n]} if n in slugs else {})})
print('outlines with no tax row',len(no),no);print('tax rows with no outline',[n for n in rows if n not in used])
for q in out: q['n']={'Hales Location':"Hale's Location"}.get(q['n'],q['n'])   # the name people know, on the page only
size=dump(ROOT/'site/state.json',sorted(out,key=lambda q:q['n']));print('state.json KB',size//1024)
for n,s in slugs.items():
    c=[ALIAS[n]] if n in ALIAS else K.get(key(n),[])
    if c: C=json.loads((ROOT/'towns'/f'{s}.json').read_text());dump(ROOT/'site/towns'/s/'tax.json',{'name':n,'year':2025,'coop':C.get('coop',''),**rows[c[0]]})
    else: print('no tax rates for',n)
