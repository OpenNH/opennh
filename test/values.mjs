// Values, zoning and starting numbers for every town, against the state's own totals. Run: node test/values.mjs
import { readFileSync, readdirSync, existsSync } from 'node:fs';
import assert from 'node:assert/strict';
import { facts } from '../site/js/facts.js';
import { localize, ASSUME } from '../site/js/bill.js';
const R = new URL('..', import.meta.url).pathname, X = process.env.NH_VALUES;
const file = (s, f) => [R + 'site/towns/' + s + '/' + f + '.json', X && X + '/' + s + '/' + f + '.json'].find(p => p && existsSync(p));
const J = (s, f) => JSON.parse(readFileSync(file(s, f)));
const here = readdirSync(R + 'towns').map(f => f.slice(0, -5)).filter(s => s !== 'salem' && file(s, 'net'));
const kinds = {}, bad = [];
let lots = 0, valued = 0, zoned = 0, low = 9, high = 0;
for (const s of here) {
  try {
    for (const f of ['values', 'zoning', 'local']) assert.ok(file(s, f), 'no ' + f + '.json');
    const net = J(s, 'net'), T = J(s, 'tax'), V = J(s, 'values'), Z = J(s, 'zoning'), F = facts(net, V, Z, T.name);
    kinds[V.k] = (kinds[V.k] || 0) + 1;
    assert.equal(Z.lots.length, net.lots.length);
    assert.ok(V.k === 'none' || V.lots.length === net.lots.length);
    localize(J(s, 'local'));
    for (const k in ASSUME) assert.ok(ASSUME[k].v >= ASSUME[k].lo && ASSUME[k].v <= ASSUME[k].hi, k + ' is ' + ASSUME[k].v);
    let sum = 0;
    net.lots.forEach((l, i) => {
      const v = F.value(i); lots++; valued += !!v; zoned += !!F.zone(i);
      if (v && !v.piece) { assert.ok(Number.isFinite(v.v) && v.v >= 0); sum += v.v; }
    });
    // what the page shows, added up, must land near the taxable total the state certified for 2025
    // raised towns are left out: they are scaled to that total, so matching it would prove nothing
    if (net.lots.length && V.k === 'ok' && !V.chk) {
      const r = sum / T.v; low = Math.min(low, r); high = Math.max(high, r);
      assert.ok(r > .8 && r < 1.15 * T.vu / T.v, 'shown values are ' + r.toFixed(2) + ' of the state total');
    }
  } catch (e) { bad.push(s + ': ' + e.message.split('\n')[0]); }
}
console.log(here.length, 'towns,', lots, 'lots,', valued, 'with a value on record,', zoned, 'with a zoning district', kinds, '| in the ok towns, shown values run', low.toFixed(2), 'to', high.toFixed(2), 'of the state total');
for (const b of bad) console.log('  PROBLEM', b);
process.exit(bad.length || !here.length ? 1 : 0);
