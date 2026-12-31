"""python3 build/pack.py   Lays the finished site out for GitHub Pages in out/: OpenNH.github.io holds the page, nh-1, nh-2 ... hold the towns (a Pages site may be at most 1 GB). Files are hard links, so this takes no extra disk."""
import json,os,shutil,pathlib
from common import ROOT,safe,dump
import sys
CAP=650e6;WF=ROOT/'build/where.json';KEEP=json.loads(WF.read_text()) if WF.exists() else {}   # which folder each town was first published in; never moves afterwards
S=ROOT/'site';O=ROOT/'out';T=S/'towns'
def link(a,b): b=pathlib.Path(b);b.parent.mkdir(parents=True,exist_ok=True);os.link(a,safe(b))
for p in (O.iterdir() if O.exists() else []):
    for q in p.iterdir():
        if q.name!='.git': shutil.rmtree(safe(q)) if q.is_dir() else safe(q).unlink()
M=O/'opennh.github.io';SKIP={'osm.json','geo.json','report.json','built.json'}   # working files the page never asks for
for f in S.rglob('*'):
    if f.is_file() and T not in f.parents and f.name not in('_test.js','_all.html','.DS_Store'): link(f,M/f.relative_to(S))
at={};load={}
for s in sorted((p.parent.name for p in T.glob('*/built.json') if p.parent.name!='salem'),key=lambda s:(s not in KEEP,s)):
    F=[f for f in (T/s).rglob('*') if f.is_file() and f.name not in SKIP];z=sum(f.stat().st_size for f in F)
    n=KEEP.get(s) or next(k for k in range(1,99) if load.get(k,0)+z<=CAP or not load.get(k))
    load[n]=load.get(n,0)+z;at[s]=f'/nh-{n}/'
    for f in F: link(f,O/f'nh-{n}'/f.relative_to(T))
link(ROOT/'docs/live-site-readme.md',M/'README.md');dump(M/'towns/index.json',at)
if '--save' in sys.argv: dump(WF,{s:int(v[4:-1]) for s,v in at.items()})
assert max(load.values())<9e8,load
OR=json.loads((S/'origins.json').read_text());miss=[s for s in at if s not in OR];assert not miss,('run build/origins.py',miss)
for p in O.iterdir():
    if not any(q.name not in('.git','.nojekyll') for q in p.iterdir()): continue
    (p/'.nojekyll').touch();print(p.name,round(sum(f.stat().st_size for f in p.rglob('*') if f.is_file() and '.git' not in f.parts)/1e6),'MB',sum(1 for f in p.rglob('*') if f.is_file() and '.git' not in f.parts),'files')
print(len(at),'towns in',len(load),'town sites')
