"""python3 build/local.py [slug ...]   Each town's own starting numbers and budget facts -> <out>/<slug>/local.json. Run after build/values.py.
Every number carries its source. A number that is not the town's own says whose it is. Nothing comes from Salem."""
import collections,json,os,pathlib,re,statistics as st,sys
from common import ROOT,dump
OUT=pathlib.Path(os.environ.get('NH_VALUES') or ROOT/'site/towns');key=lambda s:re.sub('[^A-Z]','',(s or '').upper())
S={};T={}
for p in (ROOT/'raw/stats').glob('*.json'): q=json.loads(p.read_text());S[q['slug']]=q;T[q['slug']]=json.loads((ROOT/f'site/towns/{q["slug"]}/tax.json').read_text())
H={key(k):v for k,v in json.loads((ROOT/'build/homes_2020.json').read_text()).items()};CO={k:H[key(q['name'])][2] for k,q in S.items()};CN={'001':'Belknap','003':'Carroll','005':'Cheshire','007':'Coos','009':'Grafton','011':'Hillsborough','013':'Merrimack','015':'Rockingham','017':'Strafford','019':'Sullivan'}
MIN=10;med=lambda s,k:(S[s]['med'][k][1] if S[s]['med'].get(k,[0])[0]>=MIN else None);n_=lambda s,k:S[s]['med'][k][0]
def borrowed(s,k):
    """The town's own homes, times what this kind is worth beside a typical home in the towns that have enough of them."""
    r=[(med(t,k)/med(t,'home'),t) for t in S if med(t,k) and med(t,'home')];near=[x for x,t in r if CO[t]==CO[s]];g=near if len(near)>=4 else [x for x,_ in r];return st.median(g),(f'{len(near)} {CN[CO[s]]} County towns' if g is near else f'{len(g)} New Hampshire towns')
def homeval(s):
    if med(s,'home'): return med(s,'home'),None
    a=[med(t,'home') for t in S if CO[t]==CO[s] and med(t,'home')];return st.median(a),f'{CN[CO[s]]} County'
r3=lambda v:round(v,-3)
FILE='assessed values in the state parcel file'
def values(s):
    q=S[s];nm=q['name'];o={};h,frm=homeval(s);old=' brought up to the 2025 total' if q['k']=='old' else ', which may be behind the tax bills' if q['k']=='low' else '';base=f'{nm} has too few to go by' if q['k']!='none' else f'The state file has no usable values for {nm}'
    def put(k,m,what,unit,scale=1,extra=''):
        v=med(s,m)
        if v and not frm: o[k]={'v':int((r3 if unit else round)(v*scale)),'src':f'{nm}: middle of {n_(s,m):,} {what}, {FILE}{old}.{extra}','own':1}
        else:
            # never outside what has been measured in a New Hampshire town with enough of them
            r,g=borrowed(s,m);seen=[med(t,m) for t in S if med(t,m)];x=min(max(h*r,min(seen)),max(seen));held='' if x==h*r else ' Held to the range seen in New Hampshire towns.'
            o[k]={'v':int((r3 if unit else round)(x*scale)),'src':f'{base}. Estimated from {frm or nm} home values and {what} in {g}.{held}{extra}','own':0}
    put('house','home2010','houses built since 2010',1);put('duplex','condo2000','condo homes built since 2000',1,1,' Condos stand in for townhouses.'+(' Raised condo values are rough: in Peterborough they ran high.' if q['k']=='old' else ''))
    put('apt','apt','apartment buildings of five homes or more',1,1000,' Our estimate, at 1,000 sq ft per apartment. A new building is often worth more.');o['apt']['ours']=1
    put('shop','shop','stores, per square foot',0);put('office','office','offices, per square foot',0);put('ind','ind','industrial buildings, per square foot',0)
    # what the town raises by property tax, spread over what is taxed. An average, not the cost of one more home
    t=T[s];homes=H[key(nm)][0];rate=t['town'];com=med(s,'com') or h*borrowed(s,'com')[0]
    def res(x): m=S[x]['sum'];return m['resv']/m['allv'] if m['allv'] else None
    def per(x): f=res(x);return T[x]['v']*T[x]['town']/1000*(f if f is not None else st.median(res(y) for y in S if CO[y]==CO[x] and res(y) is not None))/H[key(S[x]['name'])][0]
    unit=per(s)
    o['svcUnit']={'v':int(round(unit,-1)),'src':f'{nm}: 2025 town property tax on homes, divided by {homes:,} homes (2020 census). This is the average. One more home may cost the town less.','own':1}
    o['svcSf']={'v':round(max(0,rate*com/1000),2),'src':f'{nm}: 2025 town property tax per square foot of business space, on average. New space may cost the town less.','own':1 if med(s,'com') else 0}
    if rate<=0:   # the town still spends money on homes; it just does not raise it by property tax
        near=[x for x in S if CO[x]==CO[s] and T[x]['town']>0];why=f'{nm} raises nothing for the town by property tax, because other income covers it. This is the middle of {len(near)} {CN[CO[s]]} County towns, so the real effect on {nm} taxpayers may be smaller.'
        o['svcUnit']={'v':int(round(st.median(per(x) for x in near),-1)),'src':why,'own':0};o['svcSf']={'v':round(st.median(T[x]['town'] for x in near)*com/1000,2),'src':why,'own':0}
    return o
# ---- cost per student, by the district the state lists
PU={}
for l in (ROOT/'build/pupil_2024.txt').read_text().splitlines():
    m=re.match(r'^(\S.*?)\s{3,}(.*\S)\s*$',l)
    if m and re.search(r'[\d,]+\.\d\d|-',m[2]):
        v=re.findall(r'\$?([\d,]+\.\d\d|-)(?=\s|$)',m[2])
        if len(v)==4: PU[key(m[1])]=None if v[3]=='-' else float(v[3].replace(',',''))
AVG=PU[key('State Average (1)')];ALIAS={'MARLBOROUGH':'MARLBORO'}
def pupil(s):
    q=S[s];k=key(q['name']);v=PU.get(ALIAS.get(k,k))
    if v: return {'v':round(v),'src':f'{q["name"]} school district, 2023-24, NH Department of Education.','own':1}
    return {'v':round(AVG),'src':f'State average, 2023-24, NH Department of Education. The state lists no cost per student for {q["name"]} itself.','own':0}
# ---- what the town spends, only where the town itself reported it to the Census
G=[('Schools',('10','12','16','18')),('Police',('62',)),('Fire and ambulance',('24',)),('Roads',('44','45')),('Water, sewer and trash',('80','81','91')),('Parks and libraries',('52','61')),('Town offices',('23','25','29','31')),('Health and human services',('32','36','67','68','73','74','75','77','79')),('Building inspection',('66',))]
def census():
    B={}
    for y in(22,23,24):
        N={l[:12]:(l[12:76].strip(),l[2]) for l in (ROOT/f'raw/census/pid{y}.txt').read_text(encoding='latin1').splitlines() if l[:2]=='33' and l[2] in '23'};A=collections.defaultdict(list)
        for l in (ROOT/f'raw/census/est{y}.txt').read_text(encoding='latin1').splitlines():
            if l[:12] in N: A[l[:12]].append((l[12:15],int(l[15:27])*1000,l[-1]))
        for i,L in A.items():
            sp=[x for x in L if x[0][0] in 'EFG' or x[0]=='I89'];tot=sum(x[1] for x in sp);own=sum(x[1] for x in sp if x[2] in 'RAS')
            if tot and own>=.95*tot:
                g=[[n,sum(v for c,v,_ in sp if c[0] in 'EFG' and c[1:] in cs)] for n,cs in G];g.append(['Interest on debt',sum(v for c,v,_ in sp if c=='I89')]);g.append(['Everything else',tot-sum(v for _,v in g)]);B[key(re.sub(r' (TOWN|CITY|TOWNSHIP)$','',N[i][0]))]={'y':2000+y,'t':tot,'g':[x for x in g if x[1]>0]}
    return B
if __name__=='__main__':
    B=census();W=sys.argv[1:] or sorted(S);own=collections.Counter();rep=0
    for s in W:
        a={**values(s),'pupil':pupil(s)};o={'ver':1,'a':a};b=B.get(key(S[s]['name']))
        if b: o['spend']=b;rep+=1
        for k,v in a.items(): own[k]+=v['own']
        dump(OUT/s/'local.json',o)
    print(len(W),'towns; with the town\'s own figure:',dict(own),'; spending reported:',rep);print('not joined to a town:',sorted(set(B)-{key(q['name']) for q in S.values()}))
