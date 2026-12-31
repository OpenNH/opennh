// node test/report.mjs   The report button: the spot is right to a meter or so, the form fields exist, and nothing private rides along.
import fs from 'node:fs'; import assert from 'node:assert/strict';
const R = new URL('../', import.meta.url), O = JSON.parse(fs.readFileSync(new URL('site/origins.json', R))), here = await import('../site/js/here.js');
globalThis.fetch = async () => ({ json: async () => O }); const { latlon, link, ready } = await import('../site/js/report.js'); await ready;
// answers from pyproj, EPSG:26919 to EPSG:4326
for (const [E, N, a, b] of JSON.parse(fs.readFileSync(new URL('test/spots.json', R)))) { const [p, q] = latlon(E, N); assert.ok(Math.abs(p - a) < 1e-7 && Math.abs(q - b) < 1e-7, `${E} ${N}: ${p} ${q}`); }
const net = { lots: [{ x: 100, z: -200, a: '1 SECRET ST' }], rot: [{ i: 1 }], secs: [{ e: [[0, 1]] }], edges: [{ a: 1, b: 2 }], nodes: [[0, 0], [50, 60], [70, 80]] }, M = { center: () => [7, 8, 900] };
const form = fs.readFileSync(new URL('.github/ISSUE_TEMPLATE/wrong-on-the-map.yml', R), 'utf8');
here.open('dublin', 'Dublin', '/nh-3/');
for (const [sel, want] of [[null, '7,8'], [{ k: 'lot', i: 0 }, '100,-200'], [{ k: 'r', i: 0 }, '50,60'], [{ k: 's', i: 0 }, '50,60']]) {
  const u = new URL(link('Dublin', M, net, sel)), q = u.searchParams; assert.equal(u.origin + u.pathname, 'https://github.com/OpenNH/opennh/issues/new'); assert.equal(q.get('map'), `https://opennh.github.io/#dublin/${want}`); assert.match(q.get('spot'), /^4\d\.\d{5}, -7\d\.\d{5}$/); assert.ok(!/secret/i.test(u));
  assert.deepEqual([...q.keys()].sort(), ['map', 'spot', 'template', 'title', 'town']); assert.ok(fs.existsSync(new URL('.github/ISSUE_TEMPLATE/' + q.get('template'), R))); for (const k of ['town', 'spot', 'map']) assert.ok(form.includes(`id: ${k}\n`), k);
}
assert.equal(Object.keys(O).length, Object.keys(JSON.parse(fs.readFileSync(new URL('build/where.json', R)))).length); console.log('report button checks passed');
