// Money checks. Run: node test/bill.mjs
import { readFileSync } from 'node:fs'; import assert from 'node:assert/strict'; import { bill, levies, localize, ASSUME } from '../site/js/bill.js'; import { ready } from '../site/js/walks.js'; import { existsSync } from 'node:fs'; import { live, where } from '../tools/serve.mjs';
// a town built here is read from site/towns, any other from the live site
const J = async p => { let f = new URL('../site/towns/' + p, import.meta.url); if (process.env.NH_VALUES && !existsSync(f)) f = new URL(`file://${process.env.NH_VALUES}/${p}`); return JSON.parse(existsSync(f) ? readFileSync(f) : await live(`/nh-${where[p.split('/')[0]]}/${p}`)); }, SALEM = existsSync(new URL('../site/towns/salem/net.json', import.meta.url));
const net = async t => ready(await J(t + '/net.json'), await J(t + '/sidewalks.json'));
// Salem's own live figures through this bill: the live page says a one-lane rotary is +$13 on the average home
if (SALEM) { const S = await net('salem'), full = { vu: 9632469859, town: 42001000 / 9632469.859, school: 72150000 / 9632469.859 }, r = S.rot.findIndex(q => !q.m && q.j !== 'P'), v = bill([{ k: 'rotary', r }], S, full).on(689516); console.log('Salem control, one-lane rotary on the average home', v.toFixed(2)); assert.equal(Math.round(v), 13); }
// a town with a missing starting figure stops; it never borrows one silently
assert.throws(() => localize({ a: {} }), /house/);
assert.throws(() => levies({ vu: 1e9, town: 5 }), /school/); assert.throws(() => levies({}), /vu/);
for (const t of ['windham', 'dublin', 'manchester', ...(SALEM ? ['salem'] : [])]) {
  if (t === 'salem') continue; const own = await J(t + '/local.json'); localize(own); for (const k in own.a) assert.equal(ASSUME[k].v, own.a[k].v); const N = await net(t), T = await J(t + '/tax.json'), L = levies(T), B = (l, o) => bill(l, N, T, o), one = N.rot.findIndex(q => !q.m && q.j !== 'P');
  assert.equal(B([]).dRate, 0); const q = B([{ k: 'rotary', r: one }]), hand = 2.5e6 * .04 / (1 - 1.04 ** -20) / T.vu * 1e5; assert.ok(Math.abs(q.on(1e5) - hand) < 1e-9); assert.equal(q.dSchool, 0);
  assert.equal(B([{ k: 'rotary', r: one }], { aid: 100 }).dRate, 0); const lot = N.lots.findIndex(l => l.c === 'r'), h = B([{ k: 'build', lot, units: 10, home: 'house', stories: 2 }]), d = B([{ k: 'build', lot, bare: 1, redo: 1, was: 5e5 }]); assert.equal(h.school === 0, !!T.coop); assert.ok(d.dRate > 0 && h.added === 10 * ASSUME.house.v);
  for (const k of ['oneway', 'diet', 'lane', 'pass', 'bike', 'walk', 'slow']) for (let i = 0; i < Math.min(300, N.secs.length); i++) { const x = B([{ k, ss: [i], dir: 1, mph: 25 }]); assert.ok(Number.isFinite(x.dRate) && x.dRate >= 0 && !(x.cost && x.priv), k); }
  console.log(t.padEnd(11), 'raises $M town', (L.town / 1e6).toFixed(1), 'school', (L.school / 1e6).toFixed(1), '| rotary per $100,000 of value', q.on(1e5).toFixed(2), '| 10 houses', h.on(1e5).toFixed(2), T.coop ? '(school cost left out)' : '');
}
console.log('all money checks passed');
