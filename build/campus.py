"""python3 build/campus.py [slug ...] [--out=folder]   Redraws college buildings in towns already built: each hall's own outline from the open map,
roof shape and height measured wing by wing on the state laser survey, walls from build/campus.json. Changes only buildings.json and looks.json; lots and roads stay as they are."""
import json,math,pickle,sys,os,hashlib,collections,numpy as np
from PIL import Image
from shapely.geometry import *
from shapely.ops import unary_union
from shapely.prepared import prep
from shapely.strtree import STRtree
from shapely.affinity import translate
from common import ROOT,safe
CF=json.loads((ROOT/'build/campus.json').read_text());M=pickle.load(open(ROOT/'raw/campus/match.pkl','rb'));OUT=next((a[6:] for a in sys.argv if a.startswith('--out=')),str(ROOT/'raw/campus/out'))
want=[a for a in sys.argv[1:] if a[0]!='-'] or sorted({o['s'] for o in M if o['camp'] in CF['campus'] or o['t'].get('name') in CF['also']})
big=lambda g:max(g.geoms,key=lambda q:q.area) if hasattr(g,'geoms') and len(g.geoms) else g
polys=lambda g:[q for q in (g.geoms if hasattr(g,'geoms') else [g]) if q.geom_type=='Polygon' and not q.is_empty]
flat=lambda c:[round(v,1) for q in c for v in q[:2]];hx=lambda c:'%02x%02x%02x'%tuple(int(v) for v in c)
def rect(q):
    x,z,a,l,w=q;c,s=math.cos(a),math.sin(a);return Polygon([(x+(i*l*c-j*w*s)/2,z+(i*l*s+j*w*c)/2) for i,j in((1,1),(1,-1),(-1,-1),(-1,1))])
def shape(b):
    f=b[4];return unary_union([rect(q[:5]) for q in f]) if isinstance(f[0],list) else Polygon(list(zip(f[::2],f[1::2]))).buffer(0)
def boxes(g,top=7):
    """an outline as its largest rectangles, all turned the same way"""
    m=g.minimum_rotated_rectangle;c=list(m.exterior.coords);a=math.atan2(c[1][1]-c[0][1],c[1][0]-c[0][0])
    # the outline's own walls say which way it is turned better than the box around it
    H=collections.Counter();e=list(g.exterior.coords)
    for p,q in zip(e,e[1:]): H[round(math.degrees(math.atan2(q[1]-p[1],q[0]-p[0]))%90)%90]+=math.dist(p,q)
    if H: a=math.radians(max(H,key=lambda k:sum(H[(k+d)%90] for d in(-1,0,1))))
    ca,sa=math.cos(a),math.sin(a);R=lambda x,y:(x*ca+y*sa,-x*sa+y*ca);P=[R(*q) for q in e];x0,y0=min(p[0] for p in P),min(p[1] for p in P);l,w=max(p[0] for p in P)-x0,max(p[1] for p in P)-y0;st=max(.75,math.sqrt(l*w)/70);nu,nw=max(1,round(l/st)),max(1,round(w/st));su,sv=l/nu,w/nw;q=prep(g)
    U=lambda u,v:((x0+u)*ca-(y0+v)*sa,(x0+u)*sa+(y0+v)*ca);Mk=np.array([[q.contains(Point(U((i+.5)*su,(j+.5)*sv))) for i in range(nu)] for j in range(nw)],bool);full=Mk.sum() or 1;res=[]
    for _ in range(top):
        best=(0,);h=np.zeros(nu,int)
        for j in range(nw):
            h=np.where(Mk[j],h+1,0);stk=[]
            for i in range(nu+1):
                cur=h[i] if i<nu else 0;s0=i
                while stk and stk[-1][1]>=cur:
                    s0,hh=stk.pop()
                    if hh*(i-s0)>best[0]: best=(hh*(i-s0),s0,i-1,j-hh+1,j)
                stk.append((s0,cur))
        if best[0]<max(.035*full,24/(su*sv)): break
        _,i,k,j0,j1=best;x,y=U((i+k+1)/2*su,(j0+j1+1)/2*sv);res.append([x,y,a,(k-i+1)*su,(j1-j0+1)*sv]);Mk[j0:j1+1,i:k+1]=False
    return res
def turn(q): x,z,a,l,w=q;return [x,z,a,l,w] if l>=w else [x,z,a+math.pi/2,w,l]
LOG=[];np.seterr(all='ignore')
for slug in want:
    RAW,T=ROOT/f'raw/{slug}',ROOT/f'site/towns/{slug}';geo=json.loads((T/'geo.json').read_text());E0,N0=geo['E0'],geo['N0'];B=json.loads((T/'buildings.json').read_text());K=json.loads((T/'looks.json').read_text());lots=json.loads((T/'net.json').read_text())['lots']
    if (ROOT/f'raw/campus/was/{slug}.pkl').exists(): B,K=pickle.load(open(ROOT/f'raw/campus/was/{slug}.pkl','rb'))   # always start from the plain town, so this is safe to run again
    else: safe(ROOT/f'raw/campus/was/{slug}.pkl').parent.mkdir(parents=True,exist_ok=True);pickle.dump((B,K),open(ROOT/f'raw/campus/was/{slug}.pkl','wb'))
    n0=len(B);tl=np.load(RAW/'tall.npz');tz=tl['z'];tx,ty,tc=float(tl['x0'])-E0,N0-float(tl['y1']),float(tl['c']);nm=json.loads((RAW/'naip/done').read_text());PH={}
    def photo(g,step=2):
        o=[]
        for x,y in cells(g,step)[0][:400]:
            i,j=int((x+E0-nm['x0'])//nm['S']),int((nm['y1']-(N0-y))//nm['S'])
            if (i,j) not in PH: f=RAW/f'naip/{i}_{j}.jpg';PH[(i,j)]=np.asarray(Image.open(f)) if f.exists() else None
            if PH[(i,j)] is not None: o.append(PH[(i,j)][min(PH[(i,j)].shape[0]-1,int(nm['y1']-(N0-y)-j*nm['S'])),min(PH[(i,j)].shape[1]-1,int(x+E0-nm['x0']-i*nm['S']))])
        return np.median(np.array(o),axis=0) if o else np.array([120,118,115])
    OFF=[0,0]
    def cells(g,step=None):
        if step is None and (OFF[0] or OFF[1]): X,V=raw(translate(g,*OFF));return [(x-OFF[0],y-OFF[1]) for x,y in X],V
        return raw(g)
    def line_up(g):
        b=(0,0,0);ring=g.buffer(5).difference(g.buffer(1))
        for i in(-4,-2,0,2,4):
            for j in(-4,-2,0,2,4):
                v,w=raw(translate(g,i,j))[1],raw(translate(ring,i,j))[1]
                if len(v)<4 or len(w)<4: continue
                q=float(np.mean(np.minimum(v,8)>2.5)-np.mean(np.minimum(w,8)>2.5))-.012*math.hypot(i,j)
                if q>b[0]+1e-6: b=(q,i,j)
        return [b[1],b[2]]
    def raw(g):
        a,b,c,d=g.bounds;i0,i1,j0,j1=int((a-tx)/tc),int((c-tx)/tc)+1,int((b-ty)/tc),int((d-ty)/tc)+1;q=prep(g);X=[];V=[]
        for j in range(max(0,j0),min(tz.shape[0],j1)):
            for i in range(max(0,i0),min(tz.shape[1],i1)):
                p=(tx+(i+.5)*tc,ty+(j+.5)*tc)
                if q.contains(Point(p)): X.append(p);V.append(tz[j,i]/100)
        return X,np.array(V)
    lp=[Polygon(list(zip(q['p'][::2],q['p'][1::2]))).buffer(0) for q in lots];LT=STRtree(lp);S=[shape(b) for b in B];lot_=lambda p:next((int(i) for i in LT.query(p) if lp[int(i)].contains(p)),-1)
    mine=[];seen=set()
    for o in M:
        if o['s']!=slug or o['l'].is_empty: continue
        nmn=o['t'].get('name') or '';c=CF['campus'].get(o['camp']) or (CF['also'].get(nmn) and CF['campus'].get(CF['also'][nmn]));by=(c or {}).get('by',{});x=by.get(nmn) or by.get(o['id'])
        if x and x.get('skip'): continue
        if c is None or (o['l'].area<300 and not x): continue
        mine.append((o,c,x))
    cover=unary_union([o['l'].buffer(2.5) for o,_,_ in mine]) if mine else Polygon();free=set();LEFT=[]
    for o,c,x in mine:
        for i in o['m']:
            if i in seen: continue
            seen.add(i)
            if S[i].intersection(cover).area<.25*S[i].area: continue
            free.add(i);r=S[i].difference(cover).buffer(-2.5).buffer(2.5)
            for g in polys(r):
                v=cells(g)[1]
                if g.area>150 and len(v)>8 and np.median(v)>3: LEFT.append((g,c,i))
    new=[]   # [entry, look, old index]
    def put(g,f,lo,hi,roof,st,ex,old,lot,mk=None):
        F,wall,trim,mt=st;fr=K[old][4] if old is not None else 0;rc=np.clip((roof-38)*.86,38,225) if hi>lo else np.clip(roof*.93,50,232);new.append([[lot,0 if F<2 else 3,round(lo,1),round(hi,1),f]+([mk] if mk else []),[wall,hx(rc),trim,F,fr,0,mt|ex],old])
    def style(c,x,o):
        q={**CF['styles'][c['style']],**(CF['styles'][x['style']] if x and x.get('style') else {}),**{k:v for k,v in (x or {}).items() if k in('wall','trim','f','mt','roof','flat','gone')}};return q
    for o,c,x in mine:
        g=big(o['l']).buffer(0);nmn=o['t'].get('name') or o['id'];old=next((i for i in o['m'] if i in free),None);lot=lot_(g.representative_point());q=style(c,x,o)
        if q.get('gone'): LOG.append((slug,nmn,'gone',round(g.area)));continue
        st=(q['f'],q['wall'],q['trim'],q['mt']);t=o['t'];gi=g.buffer(-1.5);OFF[:]=line_up(g)
        V=cells(gi if not gi.is_empty else g)[1];meas=len(V)>=4 and np.mean(V>2.2)>.5;lv=float(t.get('height','0').split()[0] or 0) if t.get('height','').replace('.','').replace(' m','').isdigit() else 0
        if meas and g.area>300:
            a_,b_,c_,d_=[v+w for v,w in zip(g.buffer(-3).bounds,(*OFF,*OFF))];Z=tz[int((b_-ty)/tc):int((d_-ty)/tc)+1,int((a_-tx)/tc):int((c_-tx)/tc)+1]/100.
            if min(Z.shape)>4:
                lap=np.abs(4*Z[1:-1,1:-1]-Z[:-2,1:-1]-Z[2:,1:-1]-Z[1:-1,:-2]-Z[1:-1,2:])[Z[1:-1,1:-1]>2];rough=float(np.median(lap)) if len(lap) else 0
                if rough>5.5: meas=False;LOG.append((slug,nmn,'TREES',round(rough,1)))
        if x and x.get('h'): meas=False;lv=x['h']
        if not meas:
            h=lv or (float(t['building:levels'])*3.5+1 if t.get('building:levels','').isdigit() else 9);put(g,flat(g.simplify(.4).exterior.coords[:-1]),h,h,photo(g),st,0,old,lot);LOG.append((slug,nmn,'no survey height',round(h,1),round(g.area)));continue
        parts=[]
        for b in boxes(g):
            x0,z0,a,l,w=turn(b);R=rect([x0,z0,a,l,w]);X,v=cells(R);ca,sa=math.cos(a),math.sin(a)
            if len(v)<4: continue
            X=np.array(X)-[x0,z0];u=X[:,0]*ca+X[:,1]*sa;s=-X[:,0]*sa+X[:,1]*ca;best=None
            for along,(p,r,L,W) in enumerate([(u,s,l,w),(s,u,w,l)]):   # a ridge the long way, or the short way
                if W<6 or along and W>1.7*L: continue
                for v0 in np.arange(-W*.2,W*.21,1):   # the survey and the outline can disagree by a meter or two
                    d=np.abs(r-v0);k=(d<W/2-.4)&(np.abs(p)<L/2-(.5 if L<9 else 1.5))&(v>2)
                    if k.sum()<6: continue
                    bn=np.minimum((d[k]/1.5).astype(int),int((W/2-.4)/1.5));y=v[k];D=[];Y=[];N=[]
                    for q_ in range(bn.max()+1):
                        m=bn==q_
                        if m.sum()>1: D.append(d[k][m].mean());Y.append(np.median(y[m]));N.append(m.sum())
                    if len(D)<3: continue
                    D,Y,N=map(np.array,(D,Y,N));A=np.c_[D,np.ones(len(D))];wt=np.sqrt(N)[:,None];z=np.linalg.lstsq(A*wt,Y*wt[:,0],rcond=None)[0];e=float(np.sqrt(np.average((Y-A@z)**2,weights=N)));rise=-z[0]*W/2;mess=float(np.median(np.abs(y-(z[0]*d[k]+z[1]))))
                    if rise>1.5 and .16<-z[0]<1.9 and e<.24*rise and mess<max(.9,.3*rise):
                        sc=rise/(e+.35)/(1+.25*abs(v0))-mess
                        if best is None or sc>best[0]:
                            mid=(d<max(1.4,W*.14))&(v>2);en=mid&(np.abs(p)>L/2-W*.26);md=mid&(np.abs(p)<max(L/2-W*.5,L*.15));hip=en.sum()>1 and md.sum()>1 and np.median(v[md])-np.median(v[en])>.4*rise
                            best=(sc,z[1]-rise,z[1],hip,along)
            if best and min(w,l)>=14 and not (x or {}).get('slope'):   # a real roof slopes all the way up; a flat one with a raised middle is level nearly everywhere
                sl=(best[2]-best[1])/((w if not best[4] else l)/2);ax=(-sa,ca) if not best[4] else (ca,sa);r=s if not best[4] else u;half=(w if not best[4] else l)/2;G=[]
                for (px,py),rr in zip(X,r):
                    if not 3<abs(rr)<half-3: continue
                    i,j=int((px+x0+OFF[0]-tx)/tc),int((py+z0+OFF[1]-ty)/tc)
                    if 0<i<tz.shape[1]-1 and 0<j<tz.shape[0]-1: G.append(-math.copysign(1,rr)*((int(tz[j,i+1])-int(tz[j,i-1]))*ax[0]+(int(tz[j+1,i])-int(tz[j-1,i]))*ax[1])/(200.*tc))
                if len(G)>7 and float(np.median(G))<.45*sl: LOG.append((slug,nmn,'not a real slope',round(w),round(l),round(float(np.median(G)),2),round(sl,2)));best=None
            if best: 
                _,lo,hi,hip,al=best;b2=[x0,z0,a,l,w] if not al else [x0,z0,a+math.pi/2,w,l];parts.append(dict(b=b2,R=R,lo=max(2.6,lo),hi=hi,hip=hip,ok=1,ridge=al))
            else: parts.append(dict(b=[x0,z0,a,l,w],R=R,h=float(np.percentile(v[v>2],70)) if (v>2).any() else 4,ok=0))
        if not parts: put(g,flat(g.simplify(.4).exterior.coords[:-1]),float(np.percentile(V,85)),float(np.percentile(V,85)),photo(g),st,0,old,lot);continue
        pa=sum(p['R'].area for p in parts if p['ok']);al=sum(p['R'].area for p in parts);flt=q.get('flat');pit=not flt and pa>.3*al and al>.72*g.area
        kind='flat'
        if pit:
            kind='pitched';mainp=max((p for p in parts if p['ok']),key=lambda p:p['R'].area)
            for p in parts:   # wings run under the main roof instead of stopping at its wall
                if not p['ok'] or p is mainp: continue
                x0,z0,a,l,w=p['b'];ca,sa=math.cos(a),math.sin(a)
                for sg in(-1,1):
                    ex,ez=x0+sg*ca*l/2,z0+sg*sa*l/2;tip=Point(ex+sg*ca*2,ez+sg*sa*2);h=next((r for r in parts if r is not p and r['ok'] and r['R'].contains(tip) and abs(math.sin(r['b'][2]-a))>.7),None)
                    if h and h['hi']>=p['hi']-.6: d=min(h['b'][3:])/2*min(1,.25+(p['hi']-p['lo'])/max(1,h['hi']-h['lo'])*.75);x0+=sg*ca*d/2;z0+=sg*sa*d/2;l+=d
                p['b']=[x0,z0,a,l,w]
            first=True;roof=photo(unary_union([p['R'] for p in parts if p['ok']]))
            for p in sorted(parts,key=lambda p:-p['ok']*p['R'].area):
                if p['ok']: x0,z0,a,l,w=p['b'];s2=0 if l>=w else 1;put(g,[[round(x0,1),round(z0,1),round(a,4),round(l,1),round(w,1)]],p['lo'],p['hi'],roof,st,32 if p['hip'] and not s2 else 0,old if first else None,lot);new[-1][1][4]=K[old][4] if old is not None else 0;first=False
            rest=g.buffer(.1).difference(unary_union([p['R'] for p in parts if p['ok']]).buffer(.6));
            for r in polys(rest.buffer(-1.1).buffer(1.1)):
                v=cells(r)[1];v=v[v>2]
                if r.area>18 and len(v)>1: h=min(float(np.percentile(v,60)),mainp['hi']);put(r,flat(r.simplify(.5).exterior.coords[:-1]),h,h,photo(r),st,0,None,lot);new[-1][1][4]=K[old][4] if old is not None else 0
        else:
            H=[(p['h'] if not p['ok'] else (p['lo']+p['hi'])/2+ (p['hi']-p['lo'])*.2,p) for p in parts];H.sort(key=lambda q:-q[1]['R'].area);gr=[]
            for h,p in H:
                k=next((k for k in gr if abs(k[0]-h)<2.6),None)
                if k: k[1].append(p);k[0]=sum(z['R'].area*(z.get('h') or z.get('lo',0)) for z in k[1])/sum(z['R'].area for z in k[1]) if all('h' in z for z in k[1]) else k[0]
                else: gr.append([h,[p]])
            left=g;first=True
            if len(gr)>1: kind=f'{len(gr)} levels'
            for h,ps in sorted(gr[1:],key=lambda k:-k[0])+gr[:1]:
                r=left if ps is gr[0][1] else left.intersection(unary_union([p['R'] for p in ps]).buffer(.4,join_style=2));left=left.difference(r)
                if ps is gr[0][1] and len(gr)>1: pass
                for r in polys(r.buffer(-.3).buffer(.3,join_style=2)):
                    if r.area>20: put(r,flat(r.simplify(.4).exterior.coords[:-1]),h,h,photo(r),st,0,old if first else None,lot);new[-1][1][4]=K[old][4] if old is not None else 0;first=False
        if old is not None: free.discard(old)
        hi99=float(np.percentile(V,99.5)) if len(V) else 0;top=max(n[0][3] for n in new[-1:]);LOG.append((slug,nmn,kind,[(round(p.get('lo',p.get('h',0)),1),round(p.get('hi',p.get('h',0)),1),p['ok'],p.get('hip',0)) for p in parts][:4],round(g.area),'peak',round(float(V.max()),1),OFF[:]))
    OFF[:]=[0,0]
    for g,c,i in LEFT:
        q=CF['styles'][c['style']];v=cells(g)[1];put(g,flat(g.simplify(.5).exterior.coords[:-1]),float(np.percentile(v,70)),float(np.percentile(v,70)),photo(g),(q['f'],q['wall'],q['trim'],q['mt']),0,i if i in free else None,lot_(g.representative_point()));free.discard(i);LOG.append((slug,'(not on the open map)','kept',round(g.area)))
    for nmn,mk in {k:v for c in CF['campus'].values() for k,v in c.get('tops',{}).items()}.items():
        o=next((o for o,_,_ in mine if (o['t'].get('name') or o['id'])==nmn),None)
        if not o: continue
        for sp in mk:
            g=big(o['l']);OFF[:]=line_up(g);V=cells(g);OFF[:]=[0,0];j=int(np.argmax(V[1]));e=sp.get('at') or [round(v,1) for v in V[0][j]];a=boxes(g)[0][2];new.append([[lot_(g.representative_point()),3,2,2,flat(Point(e).buffer(.4,1).exterior.coords[:-1]),{'spire':{'at':[*e,round(a,4)],'y':sp['y'],'s':sp['s'],**({'clock':sp['clock']} if sp.get('clock') else {})}}],['ffffff','999999','ffffff',5,0,0,1],None])
    drop=set(free);idx={}
    for e,k,old in new:
        if old is not None and old not in idx: B[old]=e;K[old]=k;idx[old]=1;drop.discard(old)
        else: B.append(e);K.append(k)
    for i in sorted(drop,reverse=True):   # drawn hall by hall now: the last building takes the empty place
        e,k=B.pop(),K.pop()
        if i<len(B): B[i]=e;K[i]=k
    assert len(B)==len(K);D=f'{OUT}/{slug}';os.makedirs(D,exist_ok=True)
    for n,v in(('buildings',B),('looks',K)): open(f'{D}/{n}.json.new','w').write(json.dumps(v,separators=(',',':')));os.replace(f'{D}/{n}.json.new',f'{D}/{n}.json')
    print(slug,'college buildings',len(mine),'now',len(new),'pieces; town',n0,'->',len(B))
open(str(ROOT)+'/raw/campus/logs/'+want[0]+'.json','w').write(json.dumps(LOG,default=float))
c=collections.Counter(q[2] for q in LOG);print(c)
