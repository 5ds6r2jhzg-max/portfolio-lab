// Runs Python (Pyodide) next to the page. The page asks, this answers one question at a time.
const V = '314.0.8', CDN = `https://cdn.jsdelivr.net/pyodide/v${V}/full/`;
let py, bridge, last = 0, busy = false, marketAt = 0;
const say = (text, part) => postMessage({progress: text, part});

const idb = new Promise((ok, no) => { const r = indexedDB.open('portfolio-lab-full', 1); r.onupgradeneeded = () => r.result.createObjectStore('kv'); r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); });
const kv = async (mode, fn) => { const t = (await idb).transaction('kv', mode), q = fn(t.objectStore('kv')); return new Promise((ok, no) => { t.oncomplete = () => ok(q?.result); t.onerror = t.onabort = () => no(t.error); }); };

async function market(marketUrl) {
  if (Date.now() - marketAt < 60000) return;
  const cache = await caches.open('pl-market');
  let r = null;
  try { const x = await fetch(marketUrl, {cache: 'no-store', signal: AbortSignal.timeout(45000)}); if (x.ok) { await cache.put(marketUrl, x.clone()); r = x; marketAt = Date.now(); } } catch {}
  r ||= await cache.match(marketUrl);
  if (r) { py.FS.writeFile('/market.json', new Uint8Array(await r.arrayBuffer())); bridge?.new_market(); }
}
// The database is saved after every change, before the page hears that it worked.
async function keep() {
  const s = Number(bridge.stamp());
  if (s === last) return;
  const bytes = py.FS.readFile('/lab/data/portfolio.db');
  await kv('readwrite', k => k.put(bytes, 'db'));
  last = s;
  const day = 'day-' + new Date().toLocaleDateString('sv'), keys = (await kv('readonly', k => k.getAllKeys())).filter(x => String(x).startsWith('day-'));
  if (!keys.includes(day)) await kv('readwrite', k => { k.put(bytes, day); keys.sort().slice(0, -6).forEach(x => k.delete(x)); });
}
async function start({bundle, files, base, marketUrl}) {
  say('Loading Python', 1);
  const {loadPyodide} = await import(CDN + 'pyodide.mjs');
  py = await loadPyodide({indexURL: CDN});
  say('Loading the calculation libraries', 2);
  await py.loadPackage(['numpy', 'pandas', 'sqlite3'].filter(n => n !== 'sqlite3' || py.lockfile?.packages?.sqlite3), {messageCallback() {}});
  say('Opening the program', 3);
  py.unpackArchive(bundle, 'zip', {extractDir: '/lab'});
  const c = await caches.open(files);
  if (!await c.match(base + 'static/ready')) {
    const types = {js: 'text/javascript', css: 'text/css', json: 'application/json', woff2: 'font/woff2', html: 'text/html', ico: 'image/x-icon'};
    const walk = async d => { for (const n of py.FS.readdir(d)) { if (n[0] === '.') continue; const p = d + '/' + n;
      if (py.FS.isDir(py.FS.stat(p).mode)) await walk(p); else await c.put(base + p.slice(5), new Response(py.FS.readFile(p), {headers: {'Content-Type': (types[n.split('.').pop()] || 'application/octet-stream') + (/\.(js|css|json|html)$/.test(n) ? '; charset=utf-8' : '')}})); } };
    await walk('/lab/static');
    await c.put(base + 'static/ready', new Response('ok'));
  }
  py.FS.mkdirTree('/lab/data');
  const saved = await kv('readonly', k => k.get('db'));
  if (saved) py.FS.writeFile('/lab/data/portfolio.db', saved);
  say('Loading prices', 4);
  await market(marketUrl);
  py.runPython("import sys; sys.path.insert(0, '/lab')");
  bridge = py.pyimport('bridge');
  say('Starting', 5);
  bridge.boot();
  await keep();
  bridge.step();                                   // the first update of prices, before the page appears
  await keep();
  const names = bridge.logo_sites();
  await c.put(base + 'logos.json', new Response(names));
  const html = await (await c.match(base + 'static/index.html')).text();
  bridge.tick();
  setInterval(() => { bridge.tick(); pump(); }, 1800000);
  setTimeout(pump, 3000);
  return {html, empty: bridge.empty(), market: !!marketAt || py.FS.analyzePath('/market.json').exists};
}
async function pump() {
  if (busy) return; busy = true;
  try { const left = bridge.step(); await keep(); if (left) setTimeout(pump, 50); } finally { busy = false; }
}
const todo = {
  start,
  // Latest prices of the day, looked up while the page is on the screen.
  async live({liveUrl}) {
    const r = await fetch(liveUrl, {cache: 'no-store', signal: AbortSignal.timeout(15000)});
    if (!r.ok) return [0, null];
    py.FS.writeFile('/live.json', new Uint8Array(await r.arrayBuffer()));
    const out = JSON.parse(bridge.live());
    if (out[0]) await keep();
    return out;
  },
  async api({method, path, body, marketUrl}) {
    if (path.startsWith('/api/refresh')) { marketAt = 0; await market(marketUrl); }
    const [status, text] = JSON.parse(bridge.handle(method, path, body || ''));
    if (method !== 'GET') await keep();
    setTimeout(pump, 30);
    return {status, text};
  },
  async takeOver({text}) { const r = JSON.parse(bridge.take_over(text)); await keep(); return r; },
  async copy() { return py.FS.readFile('/lab/data/portfolio.db'); },
  async days() { return (await kv('readonly', k => k.getAllKeys())).filter(x => String(x).startsWith('day-')).sort().reverse(); },
  async restore({bytes, day}) {
    const b = day ? await kv('readonly', k => k.get(day)) : bytes;
    if (!b || new TextDecoder().decode(b.subarray(0, 15)) !== 'SQLite format 3') throw new Error('This is not a Portfolio Lab backup.');
    py.FS.writeFile('/tmp/check.db', b);
    if (!bridge.check_db('/tmp/check.db')) throw new Error('This is not a Portfolio Lab backup.');
    await kv('readwrite', k => { k.put(py.FS.readFile('/lab/data/portfolio.db'), 'day-' + new Date().toLocaleDateString('sv')); k.put(b, 'db'); });
    return true;
  },
};
// One at a time, in order.
let line = Promise.resolve();
onmessage = ({data}) => { line = line.then(async () => { try { postMessage({id: data.id, ok: await todo[data.do](data)}); } catch (e) { console.error(e); postMessage({id: data.id, error: String(e.message || e).split('\n').filter(Boolean).pop()}); } }); };
