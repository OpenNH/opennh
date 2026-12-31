"""Shared pieces. Every path this project writes must sit inside this folder."""
import json,pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parent.parent
def safe(p):
    p=pathlib.Path(p).resolve();assert ROOT in p.parents,f'refusing to write outside the project: {p}';p.parent.mkdir(parents=True,exist_ok=True);return p
def dump(p,o):
    s=json.dumps(o,separators=(',',':'));safe(p).write_text(s);return len(s)
def town(slug): return json.loads((ROOT/'towns'/f'{slug}.json').read_text())
