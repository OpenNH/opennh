"""python3 build/town.py <slug>   raw/<slug>/ -> site/towns/<slug>/{town,net,buildings,looks,addresses,osm}.json
No town-specific code belongs here. Anything set by hand goes in towns/<slug>.json under "fixes", and the count is printed."""
import json,math,os,pathlib,re,sys,base64,collections,hashlib,time
import numpy as np,networkx as nx
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
from shapely.geometry import box,Point,LineString,Polygon,MultiPolygon
from shapely.ops import unary_union,polygonize
from shapely.strtree import STRtree
from shapely.prepared import prep
import pyproj
from common import ROOT,safe,dump,town
slug=sys.argv[1];C=town(slug);RAW=ROOT/'raw'/slug;OUT=pathlib.Path(os.environ.get('NH_OUT') or ROOT/'site/towns')/slug;J=lambda n:json.loads((RAW/f'{n}.json').read_text());T0=time.time();FIX=C.get('fixes',{})
say=lambda *a:print(f'{time.time()-T0:5.1f}s',*a,flush=True);R={'slug':slug,'name':C['name'],'fixes':sum(len(v) for v in FIX.values())}
W=pyproj.Transformer.from_crs(4326,26919,always_xy=True).transform;BACK=pyproj.Transformer.from_crs(26919,4326,always_xy=True).transform
# ---- the town line and the middle of the map
def rings(g): # esri rings: clockwise is an outside edge
    o,h=[],[]
    for r in g['rings']:
        if len(r)<4: continue
        a=sum(p[0]*q[1]-q[0]*p[1] for p,q in zip(r,r[1:]));(o if a<0 else h).append(Polygon(r).buffer(0))
    u=unary_union(o);return u.difference(unary_union(h)) if h else u
def big(g):
    if hasattr(g,'geoms'): q=[k for k in g.geoms if k.geom_type=='Polygon' or hasattr(k,'geoms')];return max((big(k) for k in q),key=lambda k:k.area) if q else Polygon()
    return g if g.geom_type=='Polygon' else Polygon()
bu=big(rings(J('bound')[0]['geometry']));E0,N0=[round(v/1000)*1000 for v in(bu.centroid.x,bu.centroid.y)]
loc=lambda x,y:(x-E0,N0-y);L=lambda g:Polygon() if g.is_empty else Polygon([loc(*p[:2]) for p in g.exterior.coords],[[loc(*p[:2]) for p in i.coords] for i in g.interiors]).buffer(0)
TOWN=L(bu);PT=prep(TOWN);lon,lat=BACK(E0,N0)
flat=lambda c,k=1:[round(v,k) for p in c for v in p]
# ---- ground
d=np.load(RAW/'dem.npz');z=d['z'];dx0,dy1,dc=float(d['x0']),float(d['y1']),float(d['c']);BASE=float(math.floor(z.min())-30)
def el(x,zz): u=np.clip((np.asarray(x)+E0-dx0)/dc-.5,0,z.shape[1]-1);v=np.clip((dy1-(N0-np.asarray(zz)))/dc-.5,0,z.shape[0]-1);return nd.map_coordinates(z,[v,u],order=1)-BASE
x0,z0,x1,z1=TOWN.bounds;nd0=json.loads((RAW/'naip/done').read_text());TX,TZ=nd0['x0']-E0,N0-nd0['y1'];c=next((k for k in(20,30,38,57) if (x1-x0+600)*(z1-z0+600)/k/k<9e5),60);x0=TX-math.ceil((TX-x0+300)/c)*c;z0=TZ-math.ceil((TZ-z0+300)/c)*c;   # the ground points must fall on the photo squares' corners
nx_,nz=math.ceil((x1+300-x0)/c)+1,math.ceil((z1+300-z0)/c)+1
gx,gz=np.meshgrid(x0+np.arange(nx_)*c,z0+np.arange(nz)*c);H=el(gx,gz);HQ=min(50,math.floor(65000/(float(H.max())+50)));TG=4 if nx_*nz*c*c<2.5e8 else 8 if nx_*nz*c*c<1e9 else 12;say('ground',nx_,'x',nz,'points every',c,'m')
# ---- open map: water, parks, parking, streams, names
def shapes(q):
    if q['type']=='way':
        g=q.get('geometry') or [];p=[loc(*W(a['lon'],a['lat'])) for a in g];return [Polygon(p).buffer(0)] if len(p)>3 and p[0]==p[-1] else []
    if q['type']!='relation': return []
    out={'outer':[],'inner':[]}
    for m in q.get('members',[]):
        if m.get('geometry') and m['type']=='way' and len(m['geometry'])>1: out['inner' if m.get('role')=='inner' else 'outer'].append(LineString([loc(*W(a['lon'],a['lat'])) for a in m['geometry']]))
    o,i=[unary_union(list(polygonize(unary_union(out[k])))) if out[k] else Polygon() for k in('outer','inner')];g=o.difference(i);return list(getattr(g,'geoms',[g]))
line=lambda q:LineString([loc(*W(a['lon'],a['lat'])) for a in q['geometry']])
O=J('osm');V=J('ways');tag=lambda q:q.get('tags') or {}
wat,far,park,pitch,wet,lot,river,places=[],[],[],[],[],[],[],[];signals=[];walkways=[];sided=[]
seen=set()
for q in O:
    g=tag(q)
    if (q['type'],q['id']) in seen: continue
    seen.add((q['type'],q['id']))
    if g.get('highway')=='traffic_signals': signals.append(loc(*W(q['lon'],q['lat'])));continue
    if q['type']=='way' and g.get('highway') and len(q.get('geometry') or [])>1:
        if g.get('footway')=='sidewalk': walkways.append(line(q))
        s=g.get('sidewalk') or ('both' if g.get('sidewalk:both')=='yes' else 'left' if g.get('sidewalk:left')=='yes' else 'right' if g.get('sidewalk:right')=='yes' else '')
        if s in('both','left','right'): sided.append((line(q),s))
        continue
    if q['type']=='way' and g.get('waterway') and len(q.get('geometry') or [])>1:
        l=line(q).intersection(TOWN)
        for k in getattr(l,'geoms',[l]):
            if k.geom_type=='LineString' and k.length>40: river.append({'p':flat(k.simplify(1).coords),'w':9 if g['waterway']=='river' else 2.5})
        continue
    nm=g.get('name');sh=shapes(q)
    if nm and not (g.get('natural')=='wetland'):
        kind=0 if g.get('place') else 1 if g.get('natural')=='water' else 2 if g.get('amenity') or g.get('shop') else 3
        p=loc(*W(q['lon'],q['lat'])) if q['type']=='node' else (lambda r:(r.x,r.y))(big(unary_union(sh)).representative_point()) if sh else None
        if p and PT.contains(Point(p)): places.append((kind,-(sum(s.area for s in sh) if sh else 0),nm,p))
    for s in sh:
        if s.is_empty or not s.intersects(TOWN): continue
        i=s.intersection(TOWN)
        for k in getattr(i,'geoms',[i]):
            if k.geom_type!='Polygon' or k.area<120: continue
            if g.get('natural')=='water':
                b=k.simplify(.8);e=np.array(b.exterior.coords);y=round(float(np.percentile(el(e[:,0],e[:,1]),15)),1);wat.append({'p':flat(b.exterior.coords[:-1]),'h':[flat(r.coords[:-1]) for r in b.interiors if Polygon(r).area>150],'y':y,'n':nm or ''})
                o=s.difference(TOWN.buffer(-22))
                if s.difference(TOWN).area>200:
                    for f in getattr(o,'geoms',[o]):
                        if f.geom_type=='Polygon' and f.area>100: far.append({'y':y,'p':flat(f.simplify(.8).exterior.coords[:-1])})
            else:
                t=wet if g.get('natural')=='wetland' else pitch if g.get('leisure')=='pitch' else lot if g.get('amenity')=='parking' else park if g.get('leisure') in('park','golf_course','playground','recreation_ground') or g.get('landuse') in('cemetery','recreation_ground') else None
                if t is not None: t.append(flat(k.simplify(.8).exterior.coords[:-1]))
SEA=bool(C.get('sea'))
if SEA:   # the open map's water stops at the shore. Open sea: ground at sea level that reaches the seaward edge of the survey square, carried on to the horizon
    from scipy.ndimage import label as lab
    from shapely.affinity import translate
    dm=np.load(RAW/'dem.npz');zz=dm['z'][::2,::2];dc=float(dm['c'])*2;ax,az=float(dm['x0'])-E0,N0-float(dm['y1']);L_,_n=lab(zz<=1.4);k=(set(L_[:,-3:].ravel())|set(L_[-3:,-(L_.shape[1]//2):].ravel()))-{0};k=[q for q in k if (L_==q).sum()*dc*dc>5e5];m=np.isin(L_,k);bx=[]
    assert m.any(),'no sea found'
    LOW=float(np.median(zz[m]))-BASE-.6;OPEN=slug in('seabrook','hampton','north-hampton','rye')
    if OPEN: m[:,-4:]=True;H[:,-4:]=LOW   # nothing but ocean to the east: land the square cuts through must not run on to the horizon
    if OPEN:   # north and south edges: only the open ocean east of the beach runs on as water, not the salt marsh and harbor behind it
        for js,ks in((range(4),range(4)),(range(m.shape[0]-4,m.shape[0]),range(H.shape[0]-4,H.shape[0]))):
            ld=[int(np.nonzero(~m[j,:-4])[0].max()) for j in js if (~m[j,:-4]).any()]
            if not ld: continue
            e_=max(ld);xe=ax+e_*dc
            for j in js: m[j,:e_+1]=False
            for j in ks: w_=gx[j]<=xe;H[j]=np.where(w_&(H[j]<LOW+3),LOW+3,H[j])
    from shapely.geometry import Point
    from scipy.ndimage import distance_transform_edt as edt
    dist=edt(~m)*dc;gd=dist[np.clip(((gz-az)/dc).astype(int),0,m.shape[0]-1),np.clip(((gx-ax)/dc).astype(int),0,m.shape[1]-1)];cand=(gd<130)&(H<LOW+6);out=prep(TOWN.buffer(12));hit=[(j,i) for j,i in zip(*np.where(cand)) if not out.contains(Point(gx[j,i],gz[j,i])) and TOWN.distance(Point(gx[j,i],gz[j,i]))<160]
    for j,i in hit:   # the strip of beach between the town line and the water
        H[j,i]=LOW;q=int((gz[j,i]-az)/dc);r=int((gx[j,i]-ax)/dc)
        if 0<=q<m.shape[0] and 0<=r<m.shape[1]: m[q,r]=True
    say('shore points set to sea level',len(hit))
    for j in range(m.shape[0]):
        e=np.flatnonzero(np.diff(np.concatenate([[0],m[j].astype(int),[0]])))
        for a,b in zip(e[::2],e[1::2]): bx.append(box(ax+a*dc,az+j*dc,ax+b*dc,az+(j+1)*dc))
    near_=unary_union(bx);h_,w_=m.shape;X1,Z1=ax+w_*dc,az+h_*dc;edge=near_.intersection(unary_union([box(X1-2*dc,az,X1,Z1),box(ax,Z1-2*dc,X1,Z1)]));sw=[]
    for g in getattr(edge,'geoms',[edge]):
        if g.geom_type=='Polygon': sw.append(unary_union([g.convex_hull,translate(g.convex_hull,26000,15000)]).convex_hull)
    sea=unary_union([near_.buffer(8),unary_union(sw).difference(box(ax,az,X1-dc,Z1-dc))]).buffer(-2).simplify(9).difference(TOWN.buffer(-22))
    def cut(g):
        if g.geom_type!='Polygon': return [x for q in getattr(g,'geoms',[]) for x in cut(q)]
        if g.area<400: return []
        g=Polygon(g.exterior,[r for r in g.interiors if Polygon(r).area>3000])
        if not g.interiors: return [g]
        x=Polygon(g.interiors[0]).centroid.x;a,b,c_,d=g.bounds;return cut(g.intersection(box(a-1,b-1,x,d+1)))+cut(g.intersection(box(x,b-1,c_+1,d+1)))
    P_=cut(sea);far+=[{'y':.3,'p':flat(p.exterior.coords[:-1])} for p in P_];say('open sea pieces',len(P_),'points',sum(len(p.exterior.coords) for p in P_))
def nice(kind,a,n): return (kind==0,a)
pl=[];got=set()
for k,a,n,p in sorted(places,key=lambda q:(q[0]!=0,q[0]==3,q[1])):
    if n in got: continue
    got.add(n);pl.append([n,round(p[0]),round(p[1])])
pl=[[n,x,z] for n,x,z in C.get('label',[])]+pl[:46];say('water',len(wat),'parking',len(lot),'streams',len(river),'names',len(pl))
# ---- roads
up=C.get('road_name',C['name']).upper();RD=[q['attributes']|{'g':q['geometry']['paths']} for n in('roads_pub','roads_priv') for q in J(n) if q.get('geometry') and (q['attributes']['TOWN_NAME'] or '').upper()==up]
segs=[([loc(x,y) for x,y in p],r) for r in RD for p in r['g'] if len(p)>1]
name=lambda r:re.sub(r'^(EB|WB|NB|SB) (?=\S+ )','',re.sub(r'\s+',' ',(r['STREET'] or '')).strip(),flags=re.I);cls=lambda r:r['FUNCT_SYSTEM_DESCR'] or ''
isI=lambda r:name(r).startswith('Interstate') or 'Interstate' in cls(r) or 'Freeway' in cls(r)
isR=lambda r:bool(re.search(r'\bramp\b|\bexit \d',name(r),re.I))
ends=[q for s,p in segs if not isI(p) for q in(s[0],s[-1])];kt=cKDTree(ends);out=[]
for s,p in segs:
    cut=[0]+([i for i in range(1,len(s)-1) if kt.query_ball_point(s[i],1.0)] if not isI(p) else [])+[len(s)-1]
    out+=[(s[a:b+1],p) for a,b in zip(cut,cut[1:]) if b>a]
nodes=[];grid={}
def nid(q):
    k=(int(q[0]//2),int(q[1]//2))
    for a in(-1,0,1):
        for b in(-1,0,1):
            for n in grid.get((k[0]+a,k[1]+b),[]):
                if math.dist(nodes[n],q)<1.5: return n
    nodes.append(q);grid.setdefault(k,[]).append(len(nodes)-1);return len(nodes)-1
E=[]
for s,p in out:
    st=name(p);fs=cls(p)
    if re.search('Crossover|Emergency Access|Rest Area',st,re.I) or (p['LEGIS_CLASS']=='VI' and False): continue
    k=1 if isR(p) else 0 if isI(p) else 2 if 'Principal' in fs else 3 if 'Arterial' in fs else 4 if 'ollector' in fs else 6 if p['JURISDICTION']=='PRIVATE' else 5
    a,b=nid(s[0]),nid(s[-1]);l=LineString(s).length
    if a==b and l<30: continue
    if l<.3: s=[nodes[a],nodes[b]];l=math.dist(*s)   # a surveyed piece with no length still joins two corners
    one='One' in (p['DIRECTION_WAY'] or '');v=p['AADT'] or 0;real='Actual' in (p['AADT_SOURCE'] or '') and v>0
    E.append({'a':a,'b':b,'l':round(l,1),'n':st.title() if st.isupper() else st,'c':k,'o':int(one),'k':p['NUM_LANES'] or (1 if one else 2),'w':p['ROADWAY_WIDTH'] or 22,'v':round(v),'t':int(real),'g':p['LEGIS_CLASS'],'j':'P' if p['JURISDICTION']=='PRIVATE' else 'T' if p['JURISDICTION'] in('TOWN','CITY') else 'S','p':flat(LineString(s).simplify(.4).coords)})
deg=collections.Counter(x for e in E for x in(e['a'],e['b']));edge=TOWN.exterior;gate=[n for n in range(len(nodes)) if deg[n]==1 and edge.distance(Point(nodes[n]))<45]
G=nx.Graph();[G.add_edge(e['a'],e['b']) for e in E];[G.add_edge(n,'hub') for n in gate];main=max(nx.connected_components(G),key=len)
drop=[e for e in E if e['a'] not in main];R.update(roads_mi=round(sum(e['l'] for e in E)/1609.34,1),roads_dropped=len(drop),dropped_mi=round(sum(e['l'] for e in drop)/1609.34,2));say('road pieces',len(E),'left out',len(drop),collections.Counter(e['n'] for e in drop).most_common(5),'owners',collections.Counter(p['JURISDICTION'] for _,p in out).most_common(6))
E=[e for e in E if e['a'] in main];use=sorted({x for e in E for x in(e['a'],e['b'])});ix={n:i for i,n in enumerate(use)}
for e in E: e['a'],e['b']=ix[e['a']],ix[e['b']]
N=[nodes[n] for n in use];gate=sorted(ix[n] for n in gate if n in ix);inc=collections.defaultdict(list)
for i,e in enumerate(E): inc[e['a']].append(i);inc[e['b']].append(i)
# signals: the open map marks each approach, the state lists its own. Either one near a junction counts.
own=[q for q in J('signals') if q.get('geometry')];stp=[loc(q['geometry']['x'],q['geometry']['y']) if 'x' in q['geometry'] else loc(*q['geometry']['points'][0]) for q in own];kn=cKDTree(N);hit=collections.defaultdict(set);far_s=0
for src,a in(('state',stp),('osm',signals)):
    for q in a:
        if not TOWN.buffer(40).contains(Point(q)): continue
        k=[n for n in kn.query_ball_point(q,45) if len(inc[n])>=3 and any(E[i]['c']>=2 for i in inc[n])]
        if not k: far_s+=1;continue
        hit[min(k,key=lambda n:math.dist(N[n],q)+(0 if max(5-E[i]['c'] for i in inc[n])>0 else 15))].add(src)
sig=[]
for n in sorted(hit,key=lambda n:(-len(hit[n]),min(E[i]['c'] for i in inc[n]),-len(inc[n]))):
    if all(math.dist(N[n],N[m])>32 for m in sig): sig.append(n)
for n in FIX.get('signals_off',[]): sig=[m for m in sig if m!=n]
sig=sorted(sig);S=set(sig);R.update(signals=len(sig),signals_state=sum('state' in hit[n] for n in sig));say('signals',len(sig),'state list',len(stp),'off a junction',far_s)
# editable stretches: same rules as the Salem builder
gates=set(gate);BS=lambda s:re.sub(r'^[NSEW] ','',s);el_=lambda i:E[i]['c']>=2 and E[i]['n'] not in('','No Name') and not re.search('ramp',E[i]['n'],re.I)
stop=lambda n,nm:n in S or any(E[i]['c']<=3 for i in inc[n] if E[i]['n']!=nm) or sum(E[i]['n']==nm for i in inc[n])!=2
def label(n,nm):
    q=sorted({E[i]['n'] for i in inc[n] if E[i]['n'] not in('','No Name',nm) and 'amp' not in E[i]['n']},key=lambda s:(BS(s)==BS(nm),min(E[i]['c'] for i in inc[n] if E[i]['n']==s),s));return q[0] if q else 'highway ramp' if any('amp' in E[i]['n'] for i in inc[n]) else ''
used=set();secs=[]
for i in range(len(E)):
    if i in used or not el_(i): continue
    nm,o=E[i]['n'],E[i]['o'];ch=[(i,1)];used.add(i)
    for f in(1,0):
        while True:
            j,dd=ch[-1] if f else ch[0];e=E[j];n=(e['b'] if dd>0 else e['a']) if f else (e['a'] if dd>0 else e['b'])
            if stop(n,nm): break
            q=[q for q in inc[n] if q!=j and q not in used and el_(q) and E[q]['n']==nm and E[q]['o']==o and E[q]['j']==E[i]['j']]
            if not q: break
            q=q[0];used.add(q);d2=(1 if E[q]['a']==n else -1) if f else (1 if E[q]['b']==n else -1);ch.append((q,d2)) if f else ch.insert(0,(q,d2))
    a,b=E[ch[0][0]],E[ch[-1][0]];na=a['a'] if ch[0][1]>0 else a['b'];nb=b['b'] if ch[-1][1]>0 else b['a'];l=sum(E[q]['l'] for q,_ in ch)
    if l<25: continue
    dx,dz=N[nb][0]-N[na][0],N[nb][1]-N[na][1];br=('east' if dx>0 else 'west') if abs(dx)>abs(dz) else ('south' if dz>0 else 'north');cnt=[E[q]['v'] for q,_ in ch if E[q]['t']]
    secs.append({'n':nm,'e':ch,'l':round(l),'k':min(E[q]['k'] for q,_ in ch),'w':round(sum(E[q]['w']*E[q]['l'] for q,_ in ch)/l),'g':a['g'],'j':a['j'],'c':min(E[q]['c'] for q,_ in ch),'o':o,'from':label(na,nm),'to':label(nb,nm),'dir':br,'v':max(cnt) if cnt else 0})
rot=[];gr=collections.defaultdict(list)
for n in sorted(inc,key=lambda n:(n not in S,min(E[i]['c'] for i in inc[n]))):
    if len(inc[n])<3 or any(E[i]['c']<2 for i in inc[n]) or n in gates: continue
    ce=(int(N[n][0]//50),int(N[n][1]//50))
    if any(math.dist(N[n],N[m])<(45 if n in S else 25) for a in(-1,0,1) for b in(-1,0,1) for m in gr[(ce[0]+a,ce[1]+b)]): continue
    q=sorted({E[i]['n'] for i in inc[n] if E[i]['n'] not in('','No Name')},key=lambda s:(min(E[i]['c'] for i in inc[n] if E[i]['n']==s),s))
    if len(q)<2: continue
    gr[ce].append(n);w=[E[i]['j'] for i in inc[n]];rot.append({'i':n,'n':q[0]+' at '+next((x for x in q[1:] if x.split(' ',1)[-1]!=q[0].split(' ',1)[-1]),q[1]),'s':int(n in S),'m':int(max(E[i]['k'] for i in inc[n])>=4),'j':'S' if 'S' in w else 'P' if set(w)=={'P'} else 'T','q':int(any(E[i]['g']=='IV' for i in inc[n]))})
say('stretches',len(secs),'junctions',len(rot))
# ---- lots
CODE={'11':('r','Single-family','house',1),'12':('r','Two to four homes','duplex',0),'13':('r','Apartments, five or more','apt',0),'14':('r','Condominium','condo',0),'17':('r','Manufactured home','mobile',1),'18':('r','Manufactured home','mobile',1),'19':('r','Residential, type not stated','other',0),'20':('r','Residential building only','other',0),'22':('r','Residential land','land',0),'23':('b','Commercial land'),'24':('b','Industrial land'),'26':('b','Mixed-use land'),'27':('u','Land, use not stated'),'33':('b','Commercial'),'34':('b','Industrial'),'35':('b','Mixed use'),'37':('b','Not residential, type not stated'),'44':('b','Commercial condo'),'45':('b','Industrial condo'),'56':('r','Condo site','condo',0),'57':('u','Use not stated'),'60':('u','No use listed')}
cam=collections.defaultdict(list)
for q in J('cama'): cam[q['attributes']['U_ID']].append(q['attributes'])
ok=[n for n in range(len(N)) if n not in gates and all(E[i]['c']>=2 for i in inc[n])];ko=cKDTree([N[n] for n in ok]);near=lambda x,y:[ok[i] for i in np.atleast_1d(ko.query((x,y),k=min(3,len(ok)))[1])]
by=collections.OrderedDict();raw=J('parcels');skip=collections.Counter()
for q in raw:
    if not q.get('geometry') or not q['geometry'].get('rings'): skip['no shape']+=1;continue
    g=L(big(rings(q['geometry'])))if q['geometry']['rings'] else None;g=big(g)
    if g.is_empty or g.area<90: skip['under 90 sq m']+=1;continue
    p=g.representative_point();k=(round(p.x),round(p.y),round(g.area))   # condo units drawn on top of each other are one lot
    a=q['attributes']
    if not (a['StreetAddress'] or a['SLUC']) and a['U_ID'] not in cam and g.area>0 and min(g.area/max(1,g.length),9)<4.5: skip['road or water strip']+=1;continue
    by.setdefault(k,[g,p,[]])[2].append(a)
AD=lambda s:re.sub(r'\b([A-Z])(\w*)',lambda m:m[1]+m[2].lower(),re.sub(r'\s+',' ',(s or '').upper()).strip());lots=[];A={}
for g,p,rs in by.values():
    recs=[c for r in rs for c in cam.get(r['U_ID'],[])] ;cs=collections.Counter(r['SLUC'] for r in rs if r['SLUC'] in CODE) or collections.Counter(r['SLUC'] for r in recs if r['SLUC'] in CODE);cd=cs.most_common(1)[0][0] if cs else '60';I=CODE[cd]
    s=g.simplify(.6);m=g.minimum_rotated_rectangle;c4=list(m.exterior.coords);l1,l2=math.dist(c4[0],c4[1]),math.dist(c4[1],c4[2]);an=math.atan2(c4[1][1]-c4[0][1],c4[1][0]-c4[0][0]) if l1>=l2 else math.atan2(c4[2][1]-c4[1][1],c4[2][0]-c4[1][0]);ct=g.centroid if g.contains(g.centroid) else p
    ad=[AD(r['StreetAddress']) for r in rs+recs if (r['StreetAddress'] or '').strip()];a=next((x for x in ad if re.match(r'\d',x) and not x.startswith('0 ')),ad[0] if ad else 'No street address listed');a=re.sub(r'^0 ','',a)
    q={'a':a,'u':I[1],'c':'b' if I[0]=='u' else I[0],'zn':'','sv':0,'x':round(ct.x,1),'z':round(ct.y,1),'ac':round(g.area/4046.86,2),'pub':0,'sf':0,'t':0,'an':round(an,2),'l':round(max(l1,l2)),'w':round(min(l1,l2)),'nn':near(p.x,p.y),'p':flat(s.exterior.coords[:-1])}
    if I[0]=='r': q|={'ty':I[2],'h':I[3],'th':0}
    if I[0]=='u': q['uk']=1
    if max(len(rs),len(recs))>1: q['n']=max(len(rs),len(recs))
    lots.append(q)
    for x in set(ad):
        if re.match(r'[1-9]',x) and x not in A: A[x]=[x,round(p.x),round(p.y),near(p.x,p.y)[0],len(lots)-1]
if skip['under 90 sq m']>.9*len(raw):   # 12 towns: the state has a small circle for each lot and no lot lines. The circle still says where the address is
    lots.clear();by.clear()
    for q in raw:
        if not (q.get('geometry') or {}).get('rings'): continue
        p=L(big(rings(q['geometry']))).centroid;x=AD(q['attributes']['StreetAddress'])
        if re.match(r'[1-9]',x) and x not in A: A[x]=[x,round(p.x),round(p.y),near(p.x,p.y)[0],-1]
    R['no_lot_lines']=1;say('no lot lines from the state; addresses kept',len(A))
R.update(lots=len(lots),parcel_records=len(raw),lots_no_address=sum(q['a'][0]=='N' and 'No street' in q['a'] for q in lots),use_unknown=sum('uk' in q for q in lots),addresses=len(A));say('lots',len(lots),'of',len(raw),'records; set aside',dict(skip),collections.Counter(q['c'] for q in lots))
cover=unary_union([g.buffer(.1) for g,_,_ in by.values()]).intersection(TOWN).area/TOWN.area if by else 0;R['lot_cover_pct']=round(100*cover);say('lots cover %.0f%% of the town'%(100*cover))
# ---- buildings: outlines from the federal file, heights from the state laser survey, roof color from the photo
tl=np.load(RAW/'tall.npz');tz=tl['z'].astype('f4')/100;tx,ty,tc=float(tl['x0'])-E0,N0-float(tl['y1']),float(tl['c'])
nm=json.loads((RAW/'naip/done').read_text());PH={}
def photo(x,y):
    i,j=int((x+E0-nm['x0'])//nm['S']),int((nm['y1']-(N0-y))//nm['S'])
    if (i,j) not in PH:
        f=RAW/f'naip/{i}_{j}.jpg';PH[(i,j)]=np.asarray(Image.open(f)) if f.exists() else None
    a=PH[(i,j)]
    if a is None: return None
    u,v=int(x+E0-nm['x0']-i*nm['S']),int(nm['y1']-(N0-y)-j*nm['S']);b=a[max(0,v-1):v+2,max(0,u-1):u+2].reshape(-1,3);return np.median(b,axis=0) if len(b) else None
def pts(g,step):
    a,b,cc,dd=g.bounds;xs=np.arange(a+step/2,cc,step);ys=np.arange(b+step/2,dd,step);q=prep(g);return [(x,y) for x in xs for y in ys if q.contains(Point(x,y))]
lp=[Polygon(list(zip(q['p'][::2],q['p'][1::2]))).buffer(0) for q in lots];tr=STRtree(lp);LR=STRtree([LineString(list(zip(e['p'][::2],e['p'][1::2]))) for e in E if e['c']>=2]);er=[e for e in E if e['c']>=2]
WALLC=['eeeae0','e8e4d8','f2f0ea','d9d4c4','c9cdc9','b9c2c4','a9b4ba','8f9ca3','cfc6ae','d8cba6','c2b79c','9aa58f','8a9a86','a8705a','8c4a3e','7f8b95','6f7a80','e6dcc4','b7a98e','f4f2ee'];BIZ=['c9c4b8','b7aea0','d5d1c7','a56a52','94604c','bdb9b2','ccc8bf','8f8a84']
def boxes(g):
    """a footprint as one or two rectangles, so a house can have a pitched roof and a wing"""
    m=g.minimum_rotated_rectangle;c=list(m.exterior.coords);a=math.atan2(c[1][1]-c[0][1],c[1][0]-c[0][0]);l,w=math.dist(c[0],c[1]),math.dist(c[1],c[2])
    if g.area>.84*l*w: return [[m.centroid.x,m.centroid.y,a,l,w]]
    ca,sa=math.cos(a),math.sin(a);st=.75;nu,nw=int(l/st),int(w/st);o=c[0];q=prep(g);wu=(c[2][0]-c[1][0])/w,(c[2][1]-c[1][1])/w;M=np.array([[q.contains(Point(o[0]+ca*(i+.5)*st+wu[0]*(j+.5)*st,o[1]+sa*(i+.5)*st+wu[1]*(j+.5)*st)) for i in range(nu)] for j in range(nw)],bool);res=[]
    for _ in range(2):
        best=(0,);h=np.zeros(nu,int)
        for j in range(nw):
            h=np.where(M[j],h+1,0)
            for i in range(nu):
                if not h[i]: continue
                mn=h[i]
                for k in range(i,nu):
                    mn=min(mn,h[k])
                    if not mn: break
                    if mn*(k-i+1)>best[0]: best=(mn*(k-i+1),i,k,j-mn+1,j)
        if best[0]*st*st<(10 if res else 1): break
        _,i,k,j0,j1=best;u,v=(i+k+1)/2*st,(j0+j1+1)/2*st;res.append([o[0]+ca*u+wu[0]*v,o[1]+sa*u+wu[1]*v,a,(k-i+1)*st,(j1-j0+1)*st]);M[j0:j1+1,i:k+1]=False
    return res or [[m.centroid.x,m.centroid.y,a,l,w]]
B=[];K=[];nolot=0;lowt=0;hs=[];firsts=set();cand=[]
for q in J('bld'):
    if not q.get('geometry'): continue
    g=big(L(big(rings(q['geometry']))))
    if g.is_empty or g.area<14 or not PT.contains(g.representative_point()): continue
    cand.append((g,q['attributes']['OCC_CLS'] or ''))
# ---- buildings the federal file lacks (its smallest is about 400 square feet), from OpenStreetMap and Microsoft's building map
import small
def tall_(x,z): j=((z-ty)/tc).astype(int);i=((x-tx)/tc).astype(int);o=np.zeros(len(x));k=(j>=0)&(i>=0)&(j<tz.shape[0])&(i<tz.shape[1]);o[k]=tz[j[k],i[k]];return o
def osmline(q): e,n=W(q[::2],q[1::2]);return Polygon([(a-E0,N0-b) for a,b in zip(e,n)])
more_,whyb=small.more(TOWN,L,osmline,slug,[g for g,_ in cand],[LineString(list(zip(e['p'][::2],e['p'][1::2]))).buffer(e['w']*.3048/2) for e in E if len(e['p'])>3],[g for g in [Polygon(list(zip(w['p'][::2],w['p'][1::2]))).buffer(0) for w in wat]+([sea] if SEA else []) if not g.is_empty],tall_,photo)
R['buildings_added']=len(more_);say('buildings added',len(more_),whyb);cand+=[(g,'') for g in more_];NEWB={id(g) for g in more_}
cand.sort(key=lambda q:-q[0].area)
for bi,(g,occ) in enumerate(cand):
    p=g.representative_point();h=[int(i) for i in tr.query(p) if lp[int(i)].contains(p)];li=h[0] if h else -1;nolot+=li<0;lc=lots[li] if li>=0 else None
    f=g.buffer(-1.2) if g.area>40 else g;f=g if f.is_empty else f;v=[tz[int((y-ty)/tc),int((x-tx)/tc)] for x,y in pts(f,2) if 0<=int((y-ty)/tc)<tz.shape[0] and 0<=int((x-tx)/tc)<tz.shape[1]];v=np.array([t for t in v if t>1.6]);res=lc['c']=='r' if lc and 'uk' not in lc else occ in('Residential','')
    if lc and lc['c']=='r' and lc['ty']=='apt' and g.area>260: big_=1
    else: big_=not res and g.area>110 or g.area>420
    measured=len(v)>=3 and len(v)>.35*max(1,len(pts(f,2)))
    if measured: top=float(np.percentile(v,85 if big_ else 90))
    else: top=(7.0 if g.area>110 else 3.6 if g.area>25 else 2.7) if not big_ else 6.0;lowt+=1
    if id(g) in NEWB: top=min(top,14)   # steam or treetops, not a roof: none of these buildings is that tall
    tw=[]
    if measured and top>30 and top>2.4*float(np.median(v)):   # part of it stands far above the rest: a tower on a low base is drawn as both; a mast, a stack or wires overhead is not a roof
        md=float(np.median(v));x0_,y0_,x1_,y1_=g.bounds;i0,i1,j0,j1=int((x0_-tx)/tc),int((x1_-tx)/tc)+1,int((y0_-ty)/tc),int((y1_-ty)/tc)+1;hi=tz[j0:j1,i0:i1]>(md+top)/2;lb,nc=nd.label(hi);gi=g.buffer(-.6)
        for q in range(1,nc+1):
            jj,ii=np.nonzero(lb==q)
            if len(ii)*tc*tc<180: continue
            r_=unary_union([box(tx+(i0+i)*tc,ty+(j0+j)*tc,tx+(i0+i+1)*tc,ty+(j0+j+1)*tc) for i,j in zip(ii,jj)]);mr=r_.minimum_rotated_rectangle.intersection(gi)
            if mr.area>=180 and r_.area/mr.area>.55: tw.append((big(mr),float(np.percentile(tz[j0:j1,i0:i1][lb==q],60))))
        say('tall part',round(top,1),'over a base of',round(md,1),'towers',[(round(x.area),round(h_,1)) for x,h_ in tw]);top=md
    st_=next((q for q in C.get('steam',[]) if g.distance(Point(q[0],q[1]))<1),None)   # steam over a power plant's cooling towers read by the laser as a roof: checked by eye on the air photo, height set by hand
    if st_: top=st_[2];tw=[]
    top=max(2.6,min(top,95 if big_ else 13.5));hs.append(top);an=[]
    # which way is the street
    e=er[int(LR.nearest(p))];ln=LineString(list(zip(e['p'][::2],e['p'][1::2])));t=ln.interpolate(ln.project(p));fr=round((math.atan2(t.y-p.y,t.x-p.x)%(2*math.pi))/(2*math.pi)*64)%64
    col=[c for c in(photo(x,y) for x,y in (pts(f,3)[:24] or [(p.x,p.y)])) if c is not None];rc=np.median(np.array(col),axis=0) if col else np.array([120,118,115]);rc=np.clip((rc-38)*.86,38,225) if not big_ else np.clip(rc*.93,50,232);hx=lambda c:'%02x%02x%02x'%tuple(int(v) for v in c);rnd=int(hashlib.md5(f'{p.x:.0f},{p.y:.0f}'.encode()).hexdigest()[:6],16)
    if big_:
        kind=2 if st_ else 5 if occ in('Education','Government','Assembly') else 2 if occ=='Industrial' or(lc and lc['u'].startswith('Industrial')) else 0 if res else 1;facade={0:4,1:2,2:3,5:5}[kind];kind={5:3}.get(kind,kind);s=big(g.simplify(.5));B.append([li,kind,round(top-.5,1),round(top-.5,1),flat(s.exterior.coords[:-1])]);K.append([BIZ[rnd%len(BIZ)] if facade!=4 else WALLC[rnd%len(WALLC)],hx(rc),'ececea',facade,fr,0,1+rnd%4])
        for x_,h_ in tw: B.append([li,kind,round(h_-.5,1),round(h_-.5,1),flat(x_.simplify(.3).exterior.coords[:-1])]);K.append(list(K[-1]));hs.append(h_)
    else:
        b=boxes(g);w=min(b[0][3:]);rise=min(top*.45,w*(.36 if g.area>60 else .25));ev=max(2.2,top-rise);main=li>=0 and li not in firsts and g.area>45
        if main: firsts.add(li)
        n=max(1,round(max(b[0][3:])/3.4));x=(128 if main else 0)|(8 if main and rnd%3==0 else 0)|(16 if main and rnd%7==0 else 0)|(rnd>>8&3)<<12;B.append([li,0,round(ev,1),round(max(top,ev+.5),1),[[round(a,1) if i!=2 else round(a,2) for i,a in enumerate(q)] for q in b]]);K.append([WALLC[rnd%len(WALLC)],hx(rc),'f0f0ec',0,fr,min(n,6) if main else 0,x])
R.update(buildings=len(B),buildings_on_lot_pct=round(100*(1-nolot/max(1,len(B))),1),height_estimated=lowt,tallest_m=round(max(hs),1),median_m=round(float(np.median(hs)),1));say('buildings',len(B),'not on a lot',nolot,'height guessed',lowt,'median height %.1f m, tallest %.1f m'%(np.median(hs),max(hs)))
# ---- sidewalks on the open map today, by side
SL=[]
for s in secs:
    p=[]
    for i,dd in s['e']:
        q=list(zip(E[i]['p'][::2],E[i]['p'][1::2]));p+=q if dd>0 else q[::-1]
    SL.append(LineString(p))
ST=STRtree(SL);on=collections.defaultdict(lambda:(set(),set()))
def head(l,s): a,b=l.interpolate(max(0,s-6)),l.interpolate(min(l.length,s+6));k=math.hypot(b.x-a.x,b.y-a.y) or 1;return (b.x-a.x)/k,(b.y-a.y)/k
for l,sd in [(l,None) for l in walkways]+sided:
    for s in np.arange(1,l.length,4):
        p=l.interpolate(s);u=head(l,s);best=None
        for j in ST.query(p.buffer(18 if sd is None else 7)):
            j=int(j);q=SL[j];dd=q.distance(p)
            if dd>(secs[j]['w']*.1524+10 if sd is None else 7): continue
            t=q.project(p);v=head(q,t);dot=u[0]*v[0]+u[1]*v[1]
            if abs(dot)<.8: continue
            if best is None or dd<best[0]: best=(dd,j,t,v,dot,q)
        if not best: continue
        _,j,t,v,dot,q=best
        if sd is None: o=q.interpolate(t);side=[int((p.x-o.x)*-v[1]+(p.y-o.y)*v[0]>0)]   # 1 = right-hand side going the way the stretch runs (z points south)
        else: side=[0,1] if sd=='both' else [(0 if sd=='left' else 1) if dot>0 else (1 if sd=='left' else 0)]
        for k in side: on[j][k].add(int(t//5))
def runs(a,l):
    a=sorted(a);o=[]
    for v in a:
        if o and v*5-o[-1][1]<=30: o[-1][1]=v*5+5
        else: o.append([v*5,v*5+5])
    return [[float(x),float(min(l,y))] for x,y in o if y-x>=15]
sw=[[j,runs(on[j][0],secs[j]['l']),runs(on[j][1],secs[j]['l'])] for j in sorted(on)];sw=[q for q in sw if q[1] or q[2]];left=[q[0] for q in sw if sum(b-a for a,b in q[1])>sum(b-a for a,b in q[2])];R['sidewalk_mi']=round(sum(b-a for q in sw for k in q[1:] for a,b in k)/1609.34,1)
ver=hashlib.sha1(json.dumps([[s['n'],s['e']] for s in secs]+[r['i'] for r in rot]+[l['a'] for l in lots]).encode()).hexdigest()[:8];dump(OUT/'sidewalks.json',{'ver':ver,'s':[q+[[]] for q in sw],'med':[],'left':left})
# ---- drives and paths for drawing, and which road is on top at each bridge
dr,pa,br=[],[],[]
for q in V:
    g=tag(q)
    if q['type']!='way' or len(q.get('geometry') or [])<2: continue
    l=line(q)
    if not l.intersects(TOWN): continue
    if g.get('highway')=='service' : dr.append({'w':3.2 if g.get('service')=='driveway' else 5.6,'p':flat(l.coords)})
    elif g.get('highway') in('footway','path','cycleway'): pa.append({'w':3 if g['highway']=='cycleway' else 1.6,'p':flat(l.coords)})
    if g.get('bridge') and g['bridge']!='no' and g.get('highway'): br.append({'p':flat(l.coords),'n':g.get('name',''),'l':int(re.sub(r'\D','',g.get('layer','1')) or 1)})
dump(OUT/'osm.json',{'service':dr,'path':pa,'bridge':br})
# ---- ponds the open map lacks, from the federal water map
import ponds
have=[Polygon(list(zip(w['p'][::2],w['p'][1::2]))).buffer(0) for w in wat]+([sea] if SEA else [])
ad,why=ponds.more(TOWN,L,rings,[g for g in have if not g.is_empty],[LineString(list(zip(e['p'][::2],e['p'][1::2]))).buffer(e['w']*.3048/2+2) for e in E if len(e['p'])>3],[g for g,_ in cand],tall_,el,lambda k:ponds.looks_wet(slug,E0,N0,k,tall_))
for k in ad:
    b=k.simplify(.8);e=np.array(b.exterior.coords);wat.append({'p':flat(b.exterior.coords[:-1]),'h':[flat(r.coords[:-1]) for r in b.interiors if Polygon(r).area>150],'y':round(float(np.percentile(el(e[:,0],e[:,1]),15)),1),'n':''})
R['ponds_added']=len(ad);say('ponds added',len(ad),'left out',why)
sc={'bound':flat(TOWN.simplify(3).exterior.coords[:-1]),'terrain':{'x0':x0,'z0':z0,'nx':nx_,'nz':nz,'c':c,'q':HQ,'tg':TG,**({'rim':-3} if SEA else {}),'b64':base64.b64encode(np.clip((H+50)*HQ,0,65535).round().astype('<u2').tobytes()).decode()},'water':wat,'park':park,'pitch':pitch,'wet':wet,'lot':lot,'river':river,'trees':'','far':far}
if C.get('solid'):   # a known plant whose outline lumps many parts together: its parts, measured by hand on the laser survey
    s_=C['solid'];oc,os_=math.cos(s_['an']),math.sin(s_['an']);turn=lambda u,v:(s_['o'][0]+u*oc-v*os_,s_['o'][1]+u*os_+v*oc)
    for q in s_['at']:
        i=min((k for k,b in enumerate(B) if not isinstance(b[4][0],list)),key=lambda k:Polygon(list(zip(B[k][4][::2],B[k][4][1::2]))).distance(Point(q['in'])));bx_=[[*[round(w,1) for w in turn((a+b)/2,(c+d)/2)],s_['an'],round(b-a,1),round(d-c,1),h] for a,b,c,d,h in q['box']];tp=max([w[5] for w in bx_]+([q['dome'][4]] if q.get('dome') else []));assert Polygon(list(zip(B[i][4][::2],B[i][4][1::2]))).distance(Point(q['in']))<5,q['in']
        B[i][2]=B[i][3]=tp;B[i].append({'wall':q['wall'],'roof':q['roof'],'box':bx_,**({'dome':q['dome']} if q.get('dome') else {})})
        if q.get('edge'): B[i][4]=[round(w,1) for e in q['edge'] for w in turn(*e)]
    for i,b in enumerate(B):   # its other buildings are plain metal and concrete, not brick
        if b[0]>=0 and str(lots[b[0]].get('a') or '').startswith(s_['lot']) and b[1]!=0: K[i][0],K[i][3]=s_['gray'],3
    say('known plant drawn in parts',len(s_['at']))
dump(OUT/'town.json',sc);dump(OUT/'buildings.json',B);dump(OUT/'looks.json',K);dump(OUT/'addresses.json',sorted(A.values(),key=lambda a:(a[0].split(' ',1)[-1],int(re.match(r'\d+',a[0])[0]))))
dump(OUT/'net.json',{'ver':ver,'nodes':[[round(a,1),round(b,1)] for a,b in N],'edges':[{k:e[k] for k in('a','b','l','n','c','o','k','w','p','v')}|({'t':1} if e['t'] else {}) for e in E],'sig':sig,'gate':[[g] for g in gate],'secs':secs,'rot':rot,'lots':lots,'avg':{},'places':pl,'starts':[]})
dump(OUT/'geo.json',{'E0':E0,'N0':N0,'lat':round(lat,4),'lon':round(lon,4),'base':BASE});R.update(edges=len(E),stretches=len(secs),junctions=len(rot),acres=round(TOWN.area/4046.86),secs_build=round(time.time()-T0));dump(OUT/'report.json',R);say('done',R)
