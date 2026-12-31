"""python3 test/towns.py   Every built town: files parse, every photo tile is there, tax figures are real, nothing is empty. Flags odd ones to look at by eye."""
import json,math,pathlib,sys,statistics as st
from PIL import Image
from concurrent.futures import ProcessPoolExecutor
R=pathlib.Path(__file__).resolve().parent.parent;T=R/'site/towns'
def whole(f):   # a square that is all one kind of ground is a real picture of only 56 bytes, so small files are opened, not judged by size
    if f.stat().st_size>=400: return True
    try:
        with Image.open(f) as im: im.load();return min(im.size)>=500
    except Exception: return False
def one(s):
    D=T/s;bad=[];q={}
    try:
        J={f.stem:json.loads(f.read_text()) for f in D.glob('*.json')};n,b,k,t,x,r=[J[i] for i in('net','buildings','looks','town','tax','report')]
        for i in('roads','sidewalks','addresses','osm','geo'): J[i]
        tl=json.loads((D/'ground/tiles.json').read_text())
        for h in tl['have']:
            for p in 'gs':
                f=D/f'ground/{p}_{h}.webp'
                if not f.exists() or not whole(f): bad.append(f'no tile {p}_{h}')
        for f in('base.webp','trees.png'):
            if not (D/'ground'/f).exists(): bad.append('no '+f)
        for i in('town','county','school','state','total'):
            if not isinstance(x.get(i),(int,float)): bad.append('tax '+i)
        if not (x['vu']>0 and x['v']>0 and x['total']>=0): bad.append('tax value')
        N=len(n['nodes'])
        if len(b)!=len(k): bad.append('looks')
        if any(not(0<=e['a']<N and 0<=e['b']<N) for e in n['edges']) or any(not 0<=i<len(n['edges']) for z in n['secs'] for i,_ in z['e']): bad.append('road index')
        if any(not -1<=z[0]<len(n['lots']) for z in b): bad.append('lot index')
        if n['ver']!=J['sidewalks']['ver']: bad.append('sidewalk version')
        if not n['secs']: bad.append('no secs')
        if not n['lots'] and not (r.get('no_lot_lines') and J['addresses']): bad.append('no lots')
        if not b: bad.append('no buildings')
        W=t['water'][len(t['water'])-r.get('ponds_added',0):] if r.get('ponds_added') else []   # ponds added from the federal maps: whole shapes, none under a building
        if 'ponds_added' not in r: bad.append('ponds not run')
        if 'buildings_added' not in r or 'bridges' not in r: bad.append('small buildings or roads not run')
        if r.get('buildings_added',0)>.35*len(b): bad.append('too many buildings added')
        from shapely.geometry import Polygon,Point;from shapely.strtree import STRtree
        G=[Polygon(list(zip(w['p'][::2],w['p'][1::2]))) for w in W]
        if any(not math.isfinite(w['y']) or g.area<90 for w,g in zip(W,G)): bad.append('pond shape')
        if G:
            Q=STRtree(G);on=0
            for z in b:
                p=z[4];c=Point(p[0][:2]) if isinstance(p[0],list) else Polygon(list(zip(p[::2],p[1::2]))).buffer(0).representative_point();on+=any(G[int(i)].buffer(-3).contains(c) for i in Q.query(c))
            if on: bad.append(f'{on} buildings in added ponds')
        q={'cover':r['lot_cover_pct'],'guess':round(100*r['height_estimated']/max(1,len(b))),'unknown':round(100*r['use_unknown']/max(1,len(n['lots']))),'dropped':r['roads_dropped'],'offlot':round(100-r['buildings_on_lot_pct']),'tall':r['tallest_m'],'lots':len(n['lots']),'bld':len(b),'mb':round(sum(f.stat().st_size for f in D.rglob('*') if f.is_file())/1e6,1)}
    except Exception as e: bad.append(repr(e)[:90])
    return s,bad,q
if __name__=='__main__':
    L=sorted(p.parent.name for p in T.glob('*/built.json') if json.loads(p.read_text())['ver']==3)
    with ProcessPoolExecutor(5) as ex: O=list(ex.map(one,L))
    B=[(s,b) for s,b,_ in O if b];print(len(L),'towns checked,',len(B),'broken');[print('  BROKEN',s,b[:4]) for s,b in B];Q=[(s,q) for s,_,q in O if q]
    for k,f in(('cover',lambda v:v<70),('guess',lambda v:v>45),('unknown',lambda v:v>35),('dropped',lambda v:v>4),('offlot',lambda v:v>8),('tall',lambda v:v>70)):
        print(f"{k}: middle {st.median(q[k] for _,q in Q)}",'| odd:',[(s,q[k]) for s,q in Q if f(q[k])])
    print('total GB %.2f'%(sum(q['mb'] for _,q in Q)/1e3),'lots',sum(q['lots'] for _,q in Q),'buildings',sum(q['bld'] for _,q in Q));(R/'raw/scorecard.json').write_text(json.dumps({s:{**q,'bad':b} for s,b,q in O}))
    if '--strict' in sys.argv:
        import os;n=len([p for p in (R/'towns').glob('*.json')]);assert not B and len(L)==n,f'not ready: {len(L)} of {n} built, {len(B)} broken'
