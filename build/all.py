"""python3 build/all.py [slug ...]   Run build/setup.py once first. Builds every town that is not built yet: fetch, model, ground, roads, surface. Safe to stop and start again.
Two towns are fetched and three are built at once; a town over 220 sq km is built alone. Each town's output goes to raw/logs/<slug>.log and site/towns/index.json lists what is ready."""
import json,subprocess,sys,threading,time,pathlib,shutil
from concurrent.futures import ThreadPoolExecutor
from common import ROOT,safe,dump
FO='--fetch' in sys.argv;BO='--build' in sys.argv;want=[a for a in sys.argv[1:] if a[:2]!='--'];C={p.stem:json.loads(p.read_text()) for p in (ROOT/'towns').glob('*.json')};S={q['s']:q for q in json.loads((ROOT/'site/state.json').read_text()) if q.get('s')};VER=3
def area(q): return sum(abs(sum(r[i]*r[(i+3)%len(r)]-r[(i+2)%len(r)]*r[i+1] for i in range(0,len(r),2)))/2 for r in q['p'])/1e4
size={s:area(q) for s,q in S.items()};T=ROOT/'site/towns';lock=threading.Lock();big=threading.Semaphore(3);one=threading.Lock();st={'done':{},'failed':{}}
def ready(s):
    f=T/s/'built.json';return f.exists() and json.loads(f.read_text()).get('ver')==VER
def index():
    with lock:
        L=sorted(p.parent.name for p in T.glob('*/built.json') if json.loads(p.read_text()).get('ver')==VER);dump(T/'index.json',L);dump(ROOT/'raw/status.json',{'at':time.strftime('%H:%M:%S'),'ready':len(L),'of':len(S),'failed':st['failed']})
def step(s,n,log,to):
    r=subprocess.run([sys.executable,str(ROOT/f'build/{n}.py'),s]+(['--no-osm'] if FO else []),stdout=log,stderr=subprocess.STDOUT,timeout=to)
    if r.returncode: raise RuntimeError(n)
def fetch(s):
    for k in range(3):
        try:
            with open(safe(ROOT/f'raw/logs/{s}.log'),'a') as log:
                step(s,'fetch',log,3600);r=subprocess.run([sys.executable,str(ROOT/'build/small.py'),'--get',s],stdout=log,stderr=subprocess.STDOUT,timeout=3600)
                if r.returncode: raise RuntimeError('small')
            return True
        except Exception as e: err=str(e);time.sleep(15*(k+1))
    st['failed'][s]='fetch: '+err;print('FAILED',s,'fetch',flush=True);index();return False
def build(s):
    n=3 if size[s]>220 else 1;t=time.time()
    with one: [big.acquire() for _ in range(n)]
    try:
        with open(safe(ROOT/f'raw/logs/{s}.log'),'a') as log:
            for k in('town','ground','roads','surface'): step(s,k,log,3600)
        mb=sum(f.stat().st_size for f in (T/s).rglob('*') if f.is_file())/1e6;dump(T/s/'built.json',{'ver':VER,'mb':round(mb,1),'secs':round(time.time()-t)});st['failed'].pop(s,0);index();print(f'{s}: ready, {mb:.0f} MB, {time.time()-t:.0f}s to build',flush=True)
    except Exception as e: st['failed'][s]=str(e)[:100];print('FAILED',s,e,flush=True);index()
    finally: [big.release() for _ in range(n)]
todo=[s for s in sorted(want or S,key=lambda s:size[s]) if want or not ready(s)];t0=time.time();print(len(todo),'towns to build',flush=True);bp=ThreadPoolExecutor(3);jobs=[]
def go(s):
    if shutil.disk_usage(ROOT).free<25e9: st['failed'][s]='stopped: under 25 GB of disk left';return
    ok=fetch(s)
    if ok and FO: print(s,'fetched',flush=True)
    if ok and not FO: jobs.append(bp.submit(build,s))
if BO:   # build each town as soon as the fetching run says it has everything
    left=set(todo);log=ROOT/'raw/fetch.log'
    while left:
        t=log.read_text();got={s for s in left if f'\n{s} fetched' in t}
        for s in sorted(got,key=lambda s:size[s]): jobs.append(bp.submit(build,s))
        left-=got
        if 'finished' in t and not got: st['failed'].update({s:'not fetched' for s in left});break
        time.sleep(5)
else:
  with ThreadPoolExecutor(2) as fp: list(fp.map(go,todo))
[j.result() for j in list(jobs)];index();print('finished',f'{(time.time()-t0)/60:.0f} min','failed',st['failed'],flush=True)
