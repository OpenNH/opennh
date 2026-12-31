// node tools/serve.mjs   Runs OpenNH on this computer at http://localhost:8800. Towns you have built come from site/towns; the rest come from the live site, so you can work on the page without building anything.
import http from 'http'; import fs from 'fs'; import path from 'path'; import { pathToFileURL } from 'url';
const R = path.resolve(import.meta.dirname, '..'), SITE = path.join(R, 'site'), CACHE = path.join(R, 'raw', 'cache'), LIVE = 'https://opennh.github.io';
const MIME = { html: 'text/html', js: 'text/javascript', mjs: 'text/javascript', css: 'text/css', json: 'application/json', webp: 'image/webp', png: 'image/png', jpg: 'image/jpeg', svg: 'image/svg+xml' };
export const where = JSON.parse(fs.readFileSync(path.join(R, 'build', 'where.json'), 'utf8'));
export const built = () => { const T = path.join(SITE, 'towns'); return fs.existsSync(T) ? fs.readdirSync(T).filter(s => s !== 'salem' && fs.existsSync(path.join(T, s, 'built.json'))) : []; };
const inside = (dir, p) => { const f = path.resolve(dir, '.' + p); return f === dir || f.startsWith(dir + path.sep) ? f : null; };
export async function live(p) {   // one file of the published site, kept in raw/cache for next time
  const f = inside(CACHE, p); if (!f) throw new Error('bad path'); if (fs.existsSync(f)) return fs.readFileSync(f); const r = await fetch(LIVE + p, { redirect: 'error' }); if (!r.ok) throw Object.assign(new Error(p), { status: r.status }); const b = Buffer.from(await r.arrayBuffer()); fs.mkdirSync(path.dirname(f), { recursive: true }); const t = `${f}.${process.pid}.${Math.random().toString(36).slice(2)}`; fs.writeFileSync(t, b); fs.renameSync(t, f); return b;
}
export function serve(port = 8800) {
  const send = (o, code, type, b) => { o.writeHead(code, { 'content-type': type, 'cache-control': 'no-store' }); o.end(b); };
  return http.createServer(async (q, o) => { try {
    let p = decodeURIComponent(q.url.split('?')[0]); if (p.endsWith('/')) p += 'index.html'; const type = MIME[p.split('.').pop()] || 'application/octet-stream';
    if (p === '/towns/index.json') { const mine = new Set(built()), at = {}; for (const s in where) at[s] = `/live/nh-${where[s]}/`; for (const s of mine) at[s] = 'towns/'; return send(o, 200, type, JSON.stringify(at)); }
    if (/^\/live\/nh-\d+\//.test(p)) return send(o, 200, type, await live(p.slice(5)));
    let f = inside(SITE, p); if (process.env.NH_VALUES && f && !fs.existsSync(f) && p.startsWith('/towns/')) f = inside(process.env.NH_VALUES, p.slice(6)); if (!f || !fs.existsSync(f)) return send(o, 404, 'text/plain', ''); send(o, 200, type, fs.readFileSync(f));
  } catch (e) { send(o, e.status || 500, 'text/plain', ''); } }).listen(port, '127.0.0.1');
}
if (import.meta.url === pathToFileURL(process.argv[1]).href) { const port = +process.env.PORT || 8800; serve(port); console.log(`OpenNH is at http://localhost:${port}  (Ctrl+C stops it)`); }
