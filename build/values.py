"""python3 build/values.py [slug ...]   Assessed value and zoning for every lot -> <out>/<slug>/{values,zoning}.json, and the facts behind each town's starting numbers -> raw/stats/<slug>.json.
Records are tied to lots by position and checked by street address. Nothing is filled in by guess: a lot with no record says so.
values.json  lots: one row per lot in net.json, [value, year built, inside sq ft, kind] or 0. kind 1 = tax exempt, 2 = this lot is a smaller piece of a property whose value sits on another lot. adr: values for addresses that have no lot.
             k: add up the taxable lots, divide by the state's 2025 taxable total. Power lines, plants and pipes are left out of that sum, as the state leaves them out.
             'ok' when it is .88 to 1.12. 'over' when it is more. 'none' when most lots have no value. When it is less, the file may be old or property may be missing, and only the first may be scaled up:
             'old' needs a total under .7 even counting exempt property, a value on 93% of lots, and few values changed at the last update. Everything else is 'low' and is shown untouched. (Exeter is short on paper, yet 3,524 of 3,541 lots match the town's own list.)"""
CHECKED={'peterborough':'old','exeter':'ok'}   # compared lot by lot with the town's own public list, December 2026
import collections,glob,gzip,json,os,pathlib,pickle,re,statistics as st,sys
from concurrent.futures import ProcessPoolExecutor
from shapely.geometry import Polygon,Point
from shapely.ops import unary_union
from shapely.strtree import STRtree
from common import ROOT,safe,dump
OUT=pathlib.Path(os.environ.get('NH_VALUES') or ROOT/'site/towns');key=lambda s:re.sub('[^A-Z]','',(s or '').upper())
def rings(g):
    o,h=[],[]
    for r in g['rings']:
        if len(r)<4: continue
        a=sum(p[0]*q[1]-q[0]*p[1] for p,q in zip(r,r[1:]));(o if a<0 else h).append(Polygon(r).buffer(0))
    u=unary_union(o);return u.difference(unary_union(h)) if h else u
def split():
    """Statewide parts -> one file per town."""
    if (ROOT/'raw/bytown/done').exists(): return
    B=collections.defaultdict(list)
    for p in sorted(glob.glob(str(ROOT/'raw/values/*.gz'))):
        for f in json.loads(gzip.decompress(open(p,'rb').read())): B[key(f['attributes']['Town'])].append(f)
    for k,v in B.items(): safe(ROOT/f'raw/bytown/{k or "BLANK"}.pkl').write_bytes(pickle.dumps(v))
    Z=[]
    for p in sorted(glob.glob(str(ROOT/'raw/zoning/*.gz'))):
        for f in json.loads(gzip.decompress(open(p,'rb').read())): Z.append((f['attributes'],rings(f['geometry'])))
    safe(ROOT/'raw/bytown/zoning.pkl').write_bytes(pickle.dumps(Z));safe(ROOT/'raw/bytown/done').write_text('1')
def exempt(a):
    c=str(a['LandUseCode'] or '').strip().upper();return bool(re.search('EXEMPT|EXM|MUNIC|CHURCH|TAX EX',c) or re.match(r'9\d\d([A-Z0-9]?$|-)',c) or a['SLUC'] in('21','25','28','29','30','31','32','36') or str(a.get('IsStateOwned')).lower() in('1','yes','y','true'))
def utility(a): return a['SLUC']=='60' or a['SLUC']=='57' and bool(re.match(r'4[23]\d|414G|UTIL',str(a['LandUseCode'] or '').upper()))
norm=lambda s:re.sub(r'\s+',' ',(s or '').upper()).strip()
TR={'Allowed/Conditional':'y','Public Hearing':'h','Prohibited':'n'}
def rule(a,n):
    """One home size in one district. Only what the atlas coded; None means it did not say."""
    P={1:('F1_Family_Treatment','F1_Family_Min_Lot__ACRES_','F1_family_minimum_lot_acres_und','F1_family_minimum_lot_acres_u_1','F1_Family_Min_Road_Frontage____'),2:('F2_Family_Treatment','F2_Family_Min_Lot__ACRES_','F2_family_min_lot_acres_under_i','F2_family_min_lot_acres_under_w','F2_Family_Min_Road_Frontage____'),5:('F5__Family_Treatment','F5__Family_Min_Lot__ACRES_','F5__family_min_lot_acres_under_','F5__family_min_lot_acres_under1','F5__Family_Min_Road_Frontage___')}[n]
    t=TR.get(a[P[0]]);q={'t':t}
    if t=='n' or not t: return q
    lo,hi,ac=a[P[2]],a[P[3]],a[P[1]]
    if ac is not None: q['ac']=round(ac,2)
    if lo is not None and hi is not None and abs(hi-lo)>.01: q['ac']=[round(min(lo,hi),2),round(max(lo,hi),2)]
    if a[P[4]] is not None: q['fr']=round(a[P[4]])
    if n==5 and a['F5__Family_Max_Density__UNITS_A']: q['den']=round(a['F5__Family_Max_Density__UNITS_A'],1)
    if a.get(f'F{n}_{"_" if n==5 else ""}Family_Elderly_Housing_Only')=='Yes': q['old']=1
    if a.get(f'F{n}_{"_" if n==5 else ""}Family_Affordable_Housing_On' if n==2 else 'F5__Family_Affordable_Housing_O')=='Yes' and n>1: q['aff']=1
    return q
def district(a):
    q={'n':' '.join((a['Full_District_Name'] or a['Abbreviated_District_Name'] or a['AbbreviatedDistrict'] or '').split()),'c':' '.join((a['AbbreviatedDistrict'] or '').split()),'t':{'Primarily Residential':'r','Mixed with Residential':'m','Nonresidential':'b'}.get(a['Type_of_Zoning_District']),'nr':{'Prim. Commercial':'c','Prim. Industrial':'i','Prim. Conservation/Ag':'o'}.get(a['Type_of_Nonresidential_District']),'f1':rule(a,1),'f2':rule(a,2),'f5':rule(a,5)}
    if a['Overlay']=='Yes': q['ov']=1
    s=[a['F1_Family_Front_Setback____of_f'],a['F1_Family_Side_Setback____of_fe'],a['F1_Family_Rear_Setback____of_fe']]
    if any(v is not None for v in s): q['sb']=[None if v is None else round(v) for v in s]
    h=[v for v in(a['F1_Family_Max_Height____of_feet'],a['F2_Family_Max_Height____of_feet'],a['F5__Family_Max_Height____of_fee']) if v]
    if h: q['h']=round(max(h))
    return q
def one(slug):
    C=json.loads((ROOT/f'towns/{slug}.json').read_text());D=ROOT/'site/towns'/slug;net=json.loads((D/'net.json').read_text());geo=json.loads((D/'geo.json').read_text());tax=json.loads((D/'tax.json').read_text());adr=json.loads((D/'addresses.json').read_text());E0,N0=geo['E0'],geo['N0'];lots=net['lots']
    lp=[Polygon([(E0+x,N0-z) for x,z in zip(l['p'][::2],l['p'][1::2])]).buffer(0) for l in lots];tr=STRtree(lp) if lp else None
    p=ROOT/f'raw/bytown/{key(C["name"])}.pkl';F=pickle.loads(p.read_bytes()) if p.exists() else []
    # one property = one record number. The file repeats it for every building card and every separate piece of land
    P=collections.OrderedDict();loose=[];byadr={}
    for f in F:
        a=f['attributes'];g=rings(f['geometry']) if (f.get('geometry') or {}).get('rings') else None;pid=norm(a['PID']);k=(pid,norm(a['StreetAddress']),a['TaxTotal']) if len(pid.strip('0'))>0 else ('#',a['OBJECTID'],0);q=P.setdefault(k,{'a':a,'on':collections.Counter()})
        for key_ in('YearBuiltActual','StructureAreaNet'): q['a'][key_]=max(q['a'][key_] or 0,a[key_] or 0)
        if g is None or g.is_empty: continue
        for part in getattr(g,'geoms',[g]):
            if part.is_empty or part.geom_type!='Polygon': continue
            r=part.representative_point();h=[int(i) for i in tr.query(r) if lp[int(i)].contains(r)] if tr else []
            if h: q['on'][min(h,key=lambda i:lp[i].area)]+=part.area
    row=[0]*len(lots);same=asked=0;hold=[None]*len(lots);tot=ex=ut=0;npos=0
    for q in P.values():
        a=q['a'];v=a['TaxTotal'] or 0;e=exempt(a);u_=utility(a);ut+=v*u_;tot+=v*(not u_);ex+=v*(e and not u_);npos+=v>0
        if a['StreetAddress'] and v>0 and not e and a['SLUC'] in ('11','12','14'):
            n=norm(a['StreetAddress']);b=byadr.get(n);byadr[n]=None if n in byadr and b!=v else v
        if not q['on'] or v<=0: continue
        main,_=q['on'].most_common(1)[0]
        for i in q['on']:
            if i!=main:
                if hold[i] is None: hold[i]='piece'
                continue
            if not isinstance(hold[i],list): hold[i]=[]
            hold[i].append((v,a,e))
        if re.match(r'[1-9]',norm(a['StreetAddress'])) and re.match(r'[1-9]',lots[main]['a']): asked+=1;same+=norm(a['StreetAddress'])==norm(lots[main]['a']) or lots[main].get('n',1)>1
    for i,h in enumerate(hold):
        if h=='piece': row[i]=[0,0,0,2];continue
        if not h: continue
        taxed=[x for x in h if not x[2]];u=taxed or h;row[i]=[round(sum(x[0] for x in u)),max((x[1]['YearBuiltActual'] or 0) for x in u),round(sum(x[1]['StructureAreaNet'] or 0 for x in u)),0 if taxed else 1]
        if row[i][1]<1600 or row[i][1]>2026: row[i][1]=0
        if len(u)>1: row[i].append(len(u))
    full=sum(1 for r in row if r and (r[0] or r[3]==2));share=full/len(lots) if lots else npos/max(1,len(P));r=(tot-ex)/tax['v'];match=same/asked if asked else None
    # judged on the taxable property only
    rt=tot/tax['v'];moved=sum(bool(q['a']['TaxTotalChange']) for q in P.values())/max(1,len(P))
    k=CHECKED.get(slug) or ('none' if share<.6 or r<.3 else 'over' if r>1.12 else 'ok' if r>=.88 else 'old' if rt<.7 and share>=.93 and moved<.7 else 'low')
    va={}
    for x in adr:
        if x[4]<0:
            v=byadr.get(norm(x[0]))
            if v: va[x[0]]=round(v)
    o={'ver':net['ver'],'k':k,'r':round(r,3),'lots':row if k!='none' else []}
    if va and k!='none': o['adr']=va
    if slug=='exeter': o['chk']='Of 3,541 lots compared with the town\'s own list, 3,524 matched exactly.'
    dump(OUT/slug/'values.json',o)
    # zoning: whichever district covers most of the lot
    Z=[(a,g) for a,g in ZN if (key(a['Jurisdiction'])==key(C['name']) or key(a['Jurisdiction']) not in OTHER) and g.intersects(TB[slug])];zt=STRtree([g for _,g in Z]);names=[];idx={};zl=[];two=0;own=0
    for i,g in enumerate(lp):
        h=collections.Counter()
        for j in zt.query(g):
            j=int(j);A=Z[j][1]
            try: w=A.intersection(g).area
            except Exception: w=A.buffer(0).intersection(g).area
            if w>0: h[(Z[j][0]['Jurisdiction'],Z[j][0]['Join_'],Z[j][0]['F1_Family_Treatment'] is not None)]+=w;KEEP[(Z[j][0]['Jurisdiction'],Z[j][0]['Join_'],Z[j][0]['F1_Family_Treatment'] is not None)]=Z[j][0]
        h=collections.Counter({q:w for q,w in h.items() if w>.03*g.area});code=[q for q,_ in h.most_common() if q[2] and KEEP[q]['District_Mapped_But_Extinct']!='Yes']
        if not code: zl.append(-1);continue
        t=code[0]
        if t not in idx:
            idx[t]=len(names);d=district(KEEP[t]);J=KEEP[t]['Jurisdiction']
            if key(J)!=key(C['name']): d['j']=J;own+=1
            names.append(d)
        zl.append(idx[t]);two+=len(code)>1 and h[code[1]]>.1*g.area
        if len(code)>1 and h[code[1]]>.1*g.area: MIX.setdefault(slug,[]).append(i)
    dump(OUT/slug/'zoning.json',{'ver':net['ver'],'z':names,'lots':zl,'mix':MIX.get(slug,[])})
    # facts for the starting numbers. Values are brought to the state's 2025 total when the file is older
    f=1/r if k=='old' else 1;S=collections.defaultdict(list)
    for q in P.values():
        a=q['a'];v=(a['TaxTotal'] or 0)*f;y=a['YearBuiltActual'] or 0;s=a['StructureAreaNet'] or 0;c=a['SLUC'];lc=str(a['LandUseCode'] or '')
        if k=='none' or (k=='low' and r<.7) or exempt(a) or utility(a) or v<20000: continue
        if str(c)[:1]=='1': S['resv'].append(v)
        if c=='11' and s>400: S['home'].append(v);(S['home2010'] if y>=2010 else S['home2000'] if y>=2000 else []).append(v)
        if c=='14' and s>400: S['condo'].append(v);(S['condo2000'] if y>=2000 else []).append(v)
        if c=='13' and s>3000: S['apt'].append(v/s);(S['apt1990'] if y>=1990 else []).append(v/s)
        if c=='33' and s>800: S['com'].append(v/s);(S['shop'] if re.match(r'32[0-9]|33[0-9]',lc) else S['office'] if re.match(r'34[0-9]',lc) else []).append(v/s)
        if c=='34' and s>2000: S['ind'].append(v/s)
        if c in('33','34','35','44','45') : S['bizv'].append(v);S['bizs'].append(s)
        S['allv'].append(v)
    dump(ROOT/f'raw/stats/{slug}.json',{'slug':slug,'name':C['name'],'k':k,'r':r,'share':share,'match':match,'n':len(P),'lots':len(lots),'zoned':sum(z>=0 for z in zl)/max(1,len(zl)),'districts':len(names),'other_j':own,'two':two,'adr':len(va),'med':{a:[len(b),st.median(b)] for a,b in S.items() if b},'sum':{a:sum(S[a]) for a in('resv','allv')}})
    return slug,k,round(r,2),round(share,2),round(match,3) if match is not None else None,len(lots),round(sum(z>=0 for z in zl)/max(1,len(zl)),2),len(names),len(va)
def load():
    global ZN,TB,KEEP,MIX,OTHER
    OTHER={key(json.loads(p.read_text())['name']) for p in (ROOT/'towns').glob('*.json')}   # a neighbor's zoning never applies; a village precinct's does
    ZN=pickle.loads((ROOT/'raw/bytown/zoning.pkl').read_bytes());KEEP={};MIX={};TB={}
    for p in (ROOT/'site/towns').glob('*/geo.json'):
        g=json.loads(p.read_text());b=json.loads((p.parent/'net.json').read_text())['nodes'] if p.parent.name in WANT else None
        if b: TB[p.parent.name]=Polygon([(g['E0']+x,g['N0']-z) for x,z in b[:3]]).envelope.union(Polygon.from_bounds(min(g['E0']+x for x,_ in b)-3000,min(g['N0']-z for _,z in b)-3000,max(g['E0']+x for x,_ in b)+3000,max(g['N0']-z for _,z in b)+3000))
if __name__=='__main__':
    split();W=sys.argv[1:] or sorted(p.stem for p in (ROOT/'towns').glob('*.json') if p.stem!='salem' and (ROOT/f'site/towns/{p.stem}/net.json').exists())
    n=min(6,max(1,len(W)));parts=[W[i::n] for i in range(n)]
def work(w):
    global WANT
    WANT=set(w);load();return [one(s) for s in w]
if __name__=='__main__':
    with ProcessPoolExecutor(n) as ex: R=[x for r in ex.map(work,parts) for x in r]
    for x in sorted(R,key=lambda x:(x[1],x[2])): print(*x)
    print(collections.Counter(x[1] for x in R))
