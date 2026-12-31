"""Road shapes for drawing only: smooth centre lines, real widths, junction corners, where lines break, bridges, mapped sidewalks, crosswalks, driveways, signals.
Reads net.json, town.json and the OpenStreetMap extract. The bill never reads this file."""
import json,math,base64,collections,time,functools
T0=time.time();_p=print;print=lambda *a:_p('%5.1fs'%(time.time()-T0),*a,flush=True)
import numpy as np,shapely
from shapely.geometry import LineString,Point,Polygon,MultiPolygon,box
from shapely.ops import unary_union,substring
from shapely.strtree import STRtree
from shapely.prepared import prep
import sys;from common import ROOT,safe;D=str(ROOT/'site/towns'/sys.argv[1])+'/';net=json.load(open(D+'net.json'));t=json.load(open(D+'town.json'));T=t['terrain'];osm=json.load(open(D+'osm.json'))
E=net['edges'];N=net['nodes'];sig=set(net['sig'])
H=(np.frombuffer(base64.b64decode(T['b64']),'<u2')/T.get('q',50)-50).reshape(T['nz'],T['nx']) # same scale and same triangles as hAt() in map.js
def g(x,z):
    u=(x-T['x0'])/T['c'];v=(z-T['z0'])/T['c'];i=int(min(max(math.floor(u),0),T['nx']-2));j=int(min(max(math.floor(v),0),T['nz']-2));u=min(1,max(0,u-i));v=min(1,max(0,v-j));a,b,c,d=H[j,i],H[j,i+1],H[j+1,i],H[j+1,i+1]
    return float(a+(b-a)*u+(c-a)*v if u+v<=1 else d+(c-d)*(1-u)+(b-d)*(1-v))
half=lambda e:max(e['w']*.3048,e['k']*3.05,5.4)/2
inc=collections.defaultdict(list)
for i,e in enumerate(E): inc[e['a']].append((i,0)); inc[e['b']].append((i,1))
xy=lambda p:list(zip(p[::2],p[1::2]))
cir=lambda i:E[i]['n'].endswith(' Cir') and E[i]['o']
# smooth centre lines: a curve through every surveyed point; straight-through joints share a direction
def unit(a,b): d=math.hypot(b[0]-a[0],b[1]-a[1]) or 1;return ((b[0]-a[0])/d,(b[1]-a[1])/d)
def clean(p):
    o=[p[0]]
    for q in p[1:-1]:
        if math.dist(q,o[-1])>2.5 and math.dist(q,p[-1])>2.5:o.append(q)
    return o+[p[-1]]
C=[clean(xy(e['p'])) for e in E]
def out(i,end): p=C[i] if end==0 else C[i][::-1];return unit(p[0],p[1])
through={}
for n,l in inc.items():
    if len(l)<2: continue
    best=None
    for a in range(len(l)):
        for b in range(a+1,len(l)):
            (i,ei),(j,ej)=l[a],l[b]
            if i==j: continue
            u,v=out(i,ei),out(j,ej);cs=u[0]*v[0]+u[1]*v[1];sc=(E[i]['c']+E[j]['c'])*1.0+(0 if E[i]['n']==E[j]['n'] else 2.5)+(cs+1)*3
            if cs<-.45 and (best is None or sc<best[0]): best=(sc,l[a],l[b])
    if best: through[n]=(best[1],best[2])
def tang(i,end):
    n=E[i]['b' if end else 'a'];u=out(i,end)
    if n in through and (i,end) in through[n]:
        o=[q for q in through[n] if q!=(i,end)][0];v=out(*o);w=(u[0]-v[0],u[1]-v[1]);d=math.hypot(*w)
        if d>1.2:return (w[0]/d,w[1]/d)
    return u
def curve(i):
    p=C[i];n=len(p);m=[]
    for k in range(n):
        if k==0:m.append(tang(i,0))
        elif k==n-1:q=tang(i,1);m.append((-q[0],-q[1]))
        else:
            a,b=unit(p[k-1],p[k]),unit(p[k],p[k+1]);la,lb=math.dist(p[k-1],p[k]),math.dist(p[k],p[k+1]);w=(a[0]*lb+b[0]*la,a[1]*lb+b[1]*la);d=math.hypot(*w) or 1;m.append((w[0]/d,w[1]/d))
    o=[p[0]]
    for k in range(n-1):
        a,b=p[k],p[k+1];L=math.dist(a,b);s=max(1,min(24,math.ceil(L/6)));f=min(L,16)
        for q in range(1,s+1):
            u=q/s;h=(2*u**3-3*u*u+1,u**3-2*u*u+u,-2*u**3+3*u*u,u**3-u*u);o.append(tuple(h[0]*a[c]+h[1]*m[k][c]*f+h[2]*b[c]+h[3]*m[k+1][c]*f for c in(0,1)))
    return LineString(o).simplify(.08)
G=[curve(i) for i in range(len(E))];hw=[half(e) for e in E];B=[x.buffer(hw[i],cap_style=2) for i,x in enumerate(G)];tree=STRtree(G)
SH=max(G[i].hausdorff_distance(LineString(C[i])) for i in range(len(E)));print('largest shift from the surveyed line (m)',round(SH,1));assert SH<4
# bridges: which road is on top comes from the open map's bridge and layer tags
BR=[(LineString(xy(q['p'])),q['l'],q['n']) for q in osm['bridge']];BRT=STRtree([q[0] for q in BR]) if BR else None
def on_top(i,c):
    """the highest bridge layer mapped here that runs along road i"""
    if not BRT: return 0
    s=G[i].project(c);a,b=G[i].interpolate(max(0,s-6)).coords[0],G[i].interpolate(min(G[i].length,s+6)).coords[0];u=unit(a,b);best=0
    for k in BRT.query(c.buffer(14)):
        l,ly,_=BR[int(k)]
        if l.distance(c)>14: continue
        t=l.project(c);p,q=l.interpolate(max(0,t-6)).coords[0],l.interpolate(min(l.length,t+6)).coords[0];v=unit(p,q)
        if abs(u[0]*v[0]+u[1]*v[1])>.93: best=max(best,ly)
    return best
def top(i,j,c):
    a,b=on_top(i,c),on_top(j,c)
    return i if a>b else j if b>a else None
nobridge=[]
over=collections.defaultdict(list);pairs=[]
for i,x in enumerate(G):
    for j in tree.query(x):
        j=int(j)
        if j<=i: continue
        q=x.intersection(G[j]);sh=[Point(N[k]) for k in {E[i]['a'],E[i]['b']}&{E[j]['a'],E[j]['b']}]
        q=[c for c in getattr(q,'geoms',[q]) if not c.is_empty and all(c.distance(k)>25 for k in sh)] # two roads can meet at one place and cross at another
        if not q: continue
        c=q[0].centroid;r=top(i,j,c)
        if r is None: nobridge.append([E[i]['n'],E[j]['n'],round(c.x),round(c.y)]);continue
        lo=j if r==i else i;s=G[r].project(c);u=np.array(G[r].interpolate(s+1).coords[0])-np.array(G[r].interpolate(s-1).coords[0]);sl=G[lo].project(c);v=np.array(G[lo].interpolate(sl+1).coords[0])-np.array(G[lo].interpolate(sl-1).coords[0]);sn=abs(u[0]*v[1]-u[1]*v[0])/(np.hypot(*u)*np.hypot(*v)+1e-9)
        over[r].append((s,lo,(hw[lo]+hw[r]*math.sqrt(max(0,1-sn*sn)))/max(.35,sn)+4,c));pairs.append([r,lo,round(c.x,1),round(c.y,1)])
deck={};DK={};R=collections.defaultdict(list);LEN=[x.length for x in G]
fallf=lambda d:0 if d<=0 else d*d/2000 if d<54 else 1.458+(d-54)*.054
def spread(r,s,Y,op):
    """the crossing height, followed along the road through each junction it runs straight through"""
    R[r].append((s,Y,op))
    for end in(0,1):
        i,e,dist=r,end,(s if end==0 else LEN[r]-s);seen={r}
        while dist<260:
            n=E[i]['b' if e else 'a'];th=through.get(n,())
            if (i,e) not in th: break
            i,e=[q for q in th if q!=(i,e)][0]
            if i in seen: break
            seen.add(i);R[i].append((-dist if e==0 else LEN[i]+dist,Y,op));dist+=LEN[i];e=1-e
def lift(i,s,gr): return max([0]+[Y-fallf(abs(s-sk)-op)-gr for sk,Y,op in R[i]])
def settle():
    NL=collections.defaultdict(float)
    for i in list(R):
        for end in(0,1):
            n=E[i]['b' if end else 'a'];q=G[i].coords[-1 if end else 0];NL[n]=max(NL[n],lift(i,LEN[i]*end,g(*q[:2])))
    for i in {q for n in NL if NL[n]>.05 for q,_ in inc[n]}|set(R):
        L=LEN[i];ss=[float(v) for v in np.arange(0,L-2,5)]+[L];gr=[g(*G[i].interpolate(v).coords[0]) for v in ss];raw=[lift(i,v,w) for v,w in zip(ss,gr)];A,Z=NL[E[i]['a']]-raw[0],NL[E[i]['b']]-raw[-1];w=min(110,L)
        def sm(d):
            u=min(1,max(0,1-d/w));return u*u*(3-2*u)
        dy=[max(0,v+A*sm(q)+Z*sm(L-q)) for q,v in zip(ss,raw)]
        if max(dy)<.05: continue
        DK[i]=(lambda i,ss,dy:lambda c:g(c.x,c.y)+float(np.interp(G[i].project(c),ss,dy)))(i,ss,dy);deck[i]={'s':[round(v,1) for v in ss],'y':[round(v,2) for v in dy],'open':[],'piers':[]}
hi=[i for i in over if E[i]['c']==0]
for grp in(hi,[i for i in over if i not in hi]):
    for i in grp:
        for sk,lo,op,c in over[i]:
            need=max(g(c.x+a,c.y+b) for a in(-9,0,9) for b in(-9,0,9))
            if lo in DK:need=max(need,DK[lo](c))
            spread(i,sk,need+6.6,op)
    settle()
for i in over:
    zones=sorted([s-op,s+op] for s,_,op,_ in over[i]);z=[zones[0]]
    for a,b in zones[1:]:
        if a-z[-1][1]<14:z[-1][1]=max(z[-1][1],b)
        else:z.append([a,b])
    low={lo for _,lo,_,_ in over[i]};U=unary_union([G[j].buffer(hw[j]+1.6) for j in low]);piers=[]
    for a,b in z:
        run=[]
        for s_ in [v for v in np.arange(a+5,b-5,1.) if not U.contains(G[i].interpolate(v))]+[1e9]:
            if run and s_-run[-1]>1.5:
                if len(run)>=2:piers.append(round(float(run[len(run)//2]),1))
                run=[]
            run.append(s_)
    deck[i]['open']=[[round(float(max(0,a)),1),round(float(min(LEN[i],b)),1)] for a,b in z];deck[i]['piers']=piers
for i,d in deck.items():
    q=G[i];nb=[j for j in {int(v) for v in tree.query(q.buffer(25))} if j!=i];d['side']=['','']
    for v,w in zip(d['s'],d['y']):
        a_=q.interpolate(max(0,v-1));b_=q.interpolate(min(LEN[i],v+1));k=math.hypot(b_.x-a_.x,b_.y-a_.y) or 1;p_=q.interpolate(v);y0=g(p_.x,p_.y)+w
        for m,sg in enumerate((-1,1)):
            o_=Point(p_.x-(b_.y-a_.y)/k*sg*(hw[i]+.9),p_.y+(b_.x-a_.x)/k*sg*(hw[i]+.9));join=any(G[j].distance(o_)<hw[j]+.3 and abs((DK[j](G[j].interpolate(G[j].project(o_))) if j in DK else g(o_.x,o_.y))-y0)<2 for j in nb);d['side'][m]+='0' if join else '1'
for i,d in sorted(deck.items()):
    q=G[i];h_=[g(*q.interpolate(v).coords[0])+w for v,w in zip(d['s'],d['y'])]
    print(' deck',E[i]['n'],i,'len',round(LEN[i]),'rise',max(d['y']),'open',d['open'],'piers',d['piers'],'steepest %.0f%%, ground alone %.0f%%'%tuple(100*max([abs(b-a)/(t_-s_) for a,b,s_,t_ in zip(k,k[1:],d['s'],d['s'][1:]) if t_-s_>2] or [0]) for k in(h_,[a-b for a,b in zip(h_,d['y'])])))
tight=0
for r,lo,x,z in pairs:
    c=Point(x,z);cl=DK[r](c)-(DK[lo](c) if lo in DK else g(x,z));tight+=cl<=5
print('bridge crossings',len(pairs),'too low by our 5 m rule',tight)
bd=Polygon(xy(t['bound'])).buffer(0);zebra=[]
for s in osm['path']:
    l=LineString(xy(s['p']))
    if l.length<1 or not bd.intersects(l): continue
    for i in tree.query(l):
        i=int(i);q=l.intersection(G[i])
        for c in getattr(q,'geoms',[q]):
            if c.is_empty or c.geom_type!='Point' or E[i]['c']<=1 or i in deck: continue
            k=l.project(c);sp=G[i].project(c);a=np.array(l.interpolate(min(l.length,k+1)).coords[0])-np.array(l.interpolate(max(0,k-1)).coords[0]);b=np.array(G[i].interpolate(min(G[i].length,sp+1)).coords[0])-np.array(G[i].interpolate(max(0,sp-1)).coords[0]);sn=abs(a[0]*b[1]-a[1]*b[0])/(np.hypot(*a)*np.hypot(*b)+1e-9)
            if sn>.8 and s['w']<2 and (E[i]['c']<=4 or min(sp,G[i].length-sp)<25): zebra.append([i,round(sp,1)])
ZB=collections.defaultdict(list)
for i,q in zebra: ZB[i].append(q)
# traffic circles: follow the one-way road around until it comes back to where it started
nxt=collections.defaultdict(list);rings=set()
for i,e in enumerate(E):
    if e['o']: nxt[e['a']].append(i)
def around(start,v,path,l):
    for i in nxt[v]:
        if E[i]['b']==start: rings.add(frozenset(path+[i])) if l+LEN[i]<200 else None
        elif l+LEN[i]<200 and len(path)<7 and i not in path and all(E[j]['a']!=E[i]['b'] for j in path): around(start,E[i]['b'],path+[i],l+LEN[i])
for v in list(nxt): around(v,v,[],0)
def ring_shape(c):
    o=[];i=min(c)
    for _ in c: o+=list(G[i].coords)[:-1];i=next((j for j in c if E[j]['a']==E[i]['b']),None)
    return Polygon(o).buffer(0)
circles=[(c,q) for c in rings for q in [ring_shape(c)] if q.geom_type=='Polygon' and sum(E[i]['n'].endswith(' Cir') for i in c)>=2 and 4*math.pi*q.area/q.length**2>.8]
loop={i for c,_ in circles for i in c};cir=lambda i:i in loop
isl=[q.buffer(-max(hw[i] for i in c)-.6).simplify(.1) for c,q in circles];isl=[q for q in isl if q.geom_type=='Polygon' and q.area>8]
print('traffic circles',len(isl),'island areas',[round(q.area) for q in isl],'near',[(round(q.centroid.x),round(q.centroid.y)) for q in isl])
# junctions: rounded corners, and where each painted line has to stop
fill=[];ca=[[0,0] for _ in E];cc=[[0,0] for _ in E];cs=[[0,0,0,0] for _ in E];trim=[[0,0] for _ in E];paint=[];lights=[]
def leg(i,end): return G[i] if end==0 else LineString(list(G[i].coords)[::-1])
def at(l,s,off):
    a=l.interpolate(max(0,s-.5));b=l.interpolate(min(l.length,s+.5));d=math.hypot(b.x-a.x,b.y-a.y) or 1;ux,uz=(b.x-a.x)/d,(b.y-a.y)/d;p=l.interpolate(s);return (p.x-uz*off,p.y+ux*off,ux,uz)
for n,l in inc.items():
    if len(l)<2: continue
    L=[leg(*q) for q in l];S=[substring(x,0,min(x.length,48)) for x in L];bu=[S[k].buffer(hw[l[k][0]],cap_style=1) for k in range(len(l))];ui=unary_union(bu);dirs=[at(x,min(6,x.length/2),0)[2:] for x in S];th=through.get(n,());isC=any(cir(q[0]) for q in l)
    for a in range(len(l)):
        for b in range(a+1,len(l)):
            if l[a][0]==l[b][0]: continue
            cs_=dirs[a][0]*dirs[b][0]+dirs[a][1]*dirs[b][1];ang=math.degrees(math.acos(max(-1,min(1,cs_))))
            r=1.5 if ang<42 else 3 if isC else 8 if max(E[l[a][0]]['c'],E[l[b][0]]['c'])<=4 else 5.5
            if len(l)==2:r=3
            f=unary_union([bu[a],bu[b]]).buffer(r).buffer(-r).difference(ui).buffer(-.02)
            for q in getattr(f,'geoms',[f]):
                if q.area>.4 and q.distance(Point(N[n]))<40: fill.append((q.buffer(.25,join_style=2),min(E[l[a][0]]['c'],E[l[b][0]]['c']),n))
    if len(l)<3 and n not in sig: continue
    for k,(i,end) in enumerate(l):
        e=E[i];x=L[k];mx=min(34,x.length*.46);thru=(i,end) in th;others=[m for m in range(len(l)) if m!=k and l[m][0]!=i];ang=min((math.degrees(math.acos(max(-1,min(1,dirs[k][0]*dirs[m][0]+dirs[k][1]*dirs[m][1])))) for m in others),default=180)
        if not others: continue
        stem=[m for m in others if not(thru and l[m] in th)];merge=ang<42
        O=unary_union([bu[m] for m in others]);OS=unary_union([bu[m] for m in stem]) if stem else Point(1e7,1e7).buffer(1)
        shapely.prepare(O);shapely.prepare(OS);q_=np.arange(0,mx,1.);e0=shapely.get_coordinates(shapely.line_interpolate_point(x,np.maximum(0,q_-.5)));e1=shapely.get_coordinates(shapely.line_interpolate_point(x,np.minimum(x.length,q_+.5)));md=shapely.get_coordinates(shapely.line_interpolate_point(x,q_));dv=e1-e0;dv/=np.maximum(1e-9,np.hypot(dv[:,0],dv[:,1]))[:,None]
        def last(shape,off,pad):
            k=np.nonzero(shapely.contains_xy(shape,md[:,0]-dv[:,1]*off,md[:,1]+dv[:,0]*off))[0];v=float(q_[k[-1]])+1 if len(k) else 0
            return min(mx,v+pad) if v else 0
        rad=1 if merge or isC else 6 if e['c']<=4 else 4;h=hw[i]
        sR,sL=last(OS,h-.3,rad),last(OS,-(h-.3),rad);brk=n in sig or not thru
        cen=max(last(O,0,rad),last(O,h-.3,rad),last(O,-h+.3,rad)) if (brk or isC) and not merge else last(O,0,1) if brk else 0
        ca[i][end]=0 if merge else round(max(last(O,0,rad),last(O,h-.3,rad),last(O,-h+.3,rad)),1)
        toward=e['o']==0 or (end==1);stop=not merge and toward and (n in sig or (not thru and not cir(i) and e['c']<=5 and min(E[l[m][0]]['c'] for m in others)<=4))
        yld=isC and not cir(i) and toward
        if brk and not merge:sR=max(sR,cen);sL=max(sL,cen)
        back=cen
        if (stop or yld) and cen+2.5<mx:
            s0=cen+(1.4 if n in sig else .3)
            if stop:
                for q in ZB[i]:
                    q=q if end==0 else x.length-q
                    if cen-6<q<cen+13 and q+3.4<mx+4: s0=max(s0,q+2.6)
            # facing the junction the driver keeps right: on this leg, measured outward, that is the negative side
            lo_,hi_=(-h+.5,h-.5) if e['o'] else (-h+.5,-.25);lo_=max(lo_,-3.7*max(1,(e['k'] if e['o'] else e['k']//2)));(paint.append(['b',n,i,end,round(s0,1),round(lo_,2),round(hi_,2)]) if stop else paint.append(['y',n,i,end,round(s0,1),round(lo_,2),round(hi_,2)]));back=s0+1
        # sides are stored looking from a to b
        cc[i][end]=round(back,1)
        if end==0:cs[i][0],cs[i][1]=round(sL,1),round(sR,1)
        else:cs[i][2],cs[i][3]=round(sR,1),round(sL,1)
        if not thru and th and not merge and n not in sig:
            q=unary_union([bu[m] for m in others if l[m] in th]);v=0
            for s in np.arange(0,mx,.5):
                if q.contains(Point(at(x,s,0)[:2])):v=s
            trim[i][end]=round(max(0,v-1.5),1)
        if n in sig and toward and not merge and e['c']<=5:
            ux,uz=dirs[k];s=6
            while s<34:
                px,pz=N[n][0]-ux*s+uz*(h+1.6),N[n][1]-uz*s-ux*(h+1.6)
                if ui.buffer(1.1).contains(Point(px,pz)):s+=1
                else:break
            lights.append([round(px,1),round(pz,1),round(math.atan2(uz,ux),3),round(min(13,(h if not e['o'] else 2*h*.7)+2.2),1),n])
print('corner pieces',len(fill),'stop and yield lines',len(paint),'signal arms',len(lights))
# mapped paths: sidewalks are the ones that run beside a road; crosswalks are where one crosses it
BT=STRtree(B);BI=[b.buffer(-1) for b in B];walks=[];trail=[];drives=[]
def cut(l,S):
    k=[S[int(j)] for j in BT.query(l)]
    return l.difference(unary_union(k)) if k else l
enc=lambda l:[round(v*10) for q in l.coords for v in q]
def parts(x): return [q for q in getattr(x,'geoms',[x]) if q.geom_type=='LineString' and q.length>3]
for s in osm['path']:
    l=LineString(xy(s['p']))
    if l.length<1 or not bd.intersects(l): continue
    ds=[G[int(tree.nearest(l.interpolate(u,True)))].distance(l.interpolate(u,True)) for u in np.linspace(0,1,7)]
    side=sum(2.5<d<13 for d in ds)>=5
    for q in parts(cut(l.intersection(bd),B)): (walks if side else trail).append((q.simplify(.15),s['w']))
print('sidewalk km',round(sum(q.length for q,_ in walks)/1000,1),'other path km',round(sum(q.length for q,_ in trail)/1000,1),'crosswalks',len(zebra))
bl=json.load(open(D+'buildings.json'));shp=[]
for b in bl:
    f=b[4]
    if isinstance(f[0],list):
        for x,z,an,l,w in f:
            c,s,l,w=math.cos(an),math.sin(an),l/2,w/2;shp.append(Polygon([(x+u*c-v*s,z+u*s+v*c) for u,v in((l,w),(l,-w),(-l,-w),(-l,w))]))
    elif len(f)>=6: shp.append(Polygon(xy(f)).buffer(0))
bt=STRtree(shp)
for s in osm['service']:
    l=LineString(xy(s['p'])).intersection(bd)
    if l.is_empty: continue
    w=3.2 if s['w']<4 else 5.6;l=cut(l,BI)
    hit=[shp[int(j)] for j in bt.query(l)]
    if hit:l=l.difference(unary_union(hit).buffer(.4))
    for q in parts(l): drives.append((q.simplify(.25),w))
print('driveway and lot lane km',round(sum(q.length for q,_ in drives)/1000,1),len(drives))
out={'ver':net.get('ver'),'p':[enc(x) for x in G],'h':[round(h,2) for h in hw],'cc':cc,'ca':ca,'cs':cs,'trim':trim,'deck':{str(k):v for k,v in deck.items()},'pairs':pairs,'fill':[[c,n]+[round(v*10) for p in q.exterior.coords[:-1] for v in p] for q,c,n in fill if q.geom_type=='Polygon'],'paint':paint,'isl':[[round(v*10) for p in q.exterior.coords[:-1] for v in p] for q in isl],'lights':lights,'zebra':zebra,'walks':[[round(w*10)]+enc(q) for q,w in walks],'trail':[[round(w*10)]+enc(q) for q,w in trail if w>2],'drives':[[round(w*10)]+enc(q) for q,w in drives]}
s=json.dumps(out,separators=(',',':'));open(safe(D+'roads.json'),'w').write(s);import gzip;print('KB',len(s)//1024,'gz',len(gzip.compress(s.encode()))//1024)

print('crossings with no bridge mapped',len(nobridge),nobridge[:8])
q=json.load(open(D+'report.json'));q.update(bridges_low=tight,bridges=len(pairs),crossings_no_bridge=len(nobridge));open(safe(D+'report.json'),'w').write(json.dumps(q))
