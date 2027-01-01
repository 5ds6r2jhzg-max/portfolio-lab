// Runs Python (Pyodide) next to the page. The page asks, this answers one question at a time.
const V = '314.0.8', CDN = `https://cdn.jsdelivr.net/pyodide/v${V}/full/`;
const PY = 'pl-python-' + V;
let py, bridge, last = 0, busy = false, marketAt = 0, hold = true, first = true;
const rest = ms => new Promise(ok => setTimeout(ok, ms));
const say = (text, part) => postMessage({progress: text, part});

const idb = new Promise((ok, no) => { const r = indexedDB.open('portfolio-lab-full', 1); r.onupgradeneeded = () => r.result.createObjectStore('kv'); r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); });
const kv = async (mode, fn) => { const t = (await idb).transaction('kv', mode), q = fn(t.objectStore('kv')); return new Promise((ok, no) => { t.oncomplete = () => ok(q?.result); t.onerror = t.onabort = () => no(t.error); }); };

async function market(marketUrl) {
  if (Date.now() - marketAt < 60000) return false;
  const cache = await caches.open('pl-market');
  let b = null;
  // "no-cache" asks whether the file is newer and only then downloads it
  try { const x = await fetch(marketUrl, {cache: 'no-cache', signal: AbortSignal.timeout(45000)}); if (x.ok) { b = new Uint8Array(await x.arrayBuffer()); marketAt = Date.now(); } } catch {}
  if (!b) return false;
  const top = x => new TextDecoder().decode(x.subarray(0, 120));
  if (marketTop && marketTop === top(b)) return false;
  JSON.parse(new TextDecoder().decode(b));          // a file cut off on the way is not used
  await cache.put(marketUrl, new Response(b));
  useMarket(b, top(b));
  return true;
}
let marketTop = '';
function useMarket(b, top) { py.FS.writeFile('/market.json', b); marketTop = top; bridge?.new_market(); }
async function savedMarket(marketUrl) {
  const r = await (await caches.open('pl-market')).match(marketUrl);
  if (!r) return false;
  const b = new Uint8Array(await r.arrayBuffer());
  useMarket(b, new TextDecoder().decode(b.subarray(0, 120)));
  return true;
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
// Python and its libraries load at once, while the page still unlocks the program.
const compiled = async (cache, name) => { const r = await (await caches.open(cache)).match(name).catch(() => null); if (!r) return false; try { py.unpackArchive(await r.arrayBuffer(), 'zip', {extractDir: '/'}); return true; } catch { return false; } };
const LIBS = new URL('compiled-libraries', location.href).href, OWN = new URL('compiled-program', location.href).href;
let haveLibs = false, haveOwn = false;
const warm = (async () => {
  say('Loading Python', 1);
  const {loadPyodide} = await import(CDN + 'pyodide.mjs');
  py = await loadPyodide({indexURL: CDN, packages: ['numpy', 'pandas']});
  if (py.lockfile?.packages?.sqlite3) await py.loadPackage(['sqlite3'], {messageCallback() {}});
  say('Loading the calculation libraries', 2);
  haveLibs = await compiled(PY, LIBS);
  py.runPython('import importlib; importlib.invalidate_caches(); import pandas');
})();
warm.catch(() => {});
async function start({bundle, files, base, marketUrl}) {
  await warm;
  say('Opening the program', 3);
  py.unpackArchive(bundle, 'zip', {extractDir: '/lab'});
  const c = await caches.open(files);
  haveOwn = await compiled(files, OWN);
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
  const saved_prices = await savedMarket(marketUrl);
  if (!saved_prices || !saved) await market(marketUrl).catch(console.error);
  py.runPython("import sys, importlib; importlib.invalidate_caches(); sys.path.insert(0, '/lab')");
  bridge = py.pyimport('bridge');
  say('Starting', 5);
  bridge.boot();
  await keep();
  const again = saved_prices && bridge.used_before();
  if (!again) { await one(); await keep(); first = false; }        // the first time, prices come before the page
  const names = bridge.logo_sites();
  await c.put(base + 'logos.json', new Response(names));
  const html = await (await c.match(base + 'static/index.html')).text();
  setInterval(() => { bridge.tick(); pump(); }, 1800000);
  setTimeout(() => after(again, marketUrl, files).catch(console.error), again ? 900 : 3000);
  return {html, empty: bridge.empty(), market: !!marketAt || py.FS.analyzePath('/market.json').exists};
}
// A download from another site; pages that need the same one at once share it.
const coming = new Map();
function outside(url) {
  if (!coming.has(url)) coming.set(url, (async () => { try { const x = await fetch(url, {credentials: 'omit', signal: AbortSignal.timeout(20000)}); return [x.status, await x.text()]; } catch { return [0, '']; } finally { setTimeout(() => coming.delete(url), 30000); } })());
  return coming.get(url);
}
let asked = 0;
async function question(path) {
  const id = ++asked;
  for (;;) {
    const [status, text] = JSON.parse(bridge.ask(id, path));
    if (status) { setTimeout(pump, 30); return {status, text}; }
    bridge.page_fetched(id, text, ...await outside(text));
  }
}
// Runs one job. When it needs a download, that happens here while the pages go on working.
async function one() {
  for (;;) {
    const r = bridge.step();
    if (typeof r !== 'string') return r;
    bridge.fetched(r, ...await outside(r));
  }
}
async function pump() {
  if (busy || hold) return; busy = true;
  let left = 0;
  try { left = await one(); await keep(); } finally { busy = false; }
  if (left) setTimeout(pump, 50);
}
// Once the page is there: newer prices, then the world figures, then what makes the next start faster.
async function after(again, marketUrl, files) {
  if (again) {
    try { if (await market(marketUrl)) bridge.fresh(); } catch (e) { console.error(e); }
    busy = true;
    try { await one(); await keep(); } finally { busy = false; first = false; }
  }
  postMessage({ready: true});
  bridge.tick(); hold = false; pump();
  if (haveLibs && haveOwn) return;
  await rest(8000);
  const all = JSON.parse(bridge.to_translate());
  for (const [done, cache, name, mine] of [[haveLibs, PY, LIBS, all.filter(f => !f.startsWith('/lab/'))], [haveOwn, files, OWN, all.filter(f => f.startsWith('/lab/'))]]) {
    if (done) continue;
    for (let i = 0; i < mine.length; i += 6) { bridge.translate(JSON.stringify(mine.slice(i, i + 6))); await rest(60); }
    bridge.translated(JSON.stringify(mine), '/tmp/compiled.zip');
    await (await caches.open(cache)).put(name, new Response(py.FS.readFile('/tmp/compiled.zip')));
    py.FS.unlink('/tmp/compiled.zip');
  }
}
const todo = {
  start,
  // Latest prices of the day, looked up while the page is on the screen.
  async live({liveUrl}) {
    if (first) return [0, null];
    const r = await fetch(liveUrl, {cache: 'no-store', signal: AbortSignal.timeout(15000)});
    if (!r.ok) return [0, null];
    py.FS.writeFile('/live.json', new Uint8Array(await r.arrayBuffer()));
    const out = JSON.parse(bridge.live());
    if (out[0]) await keep();
    return out;
  },
  async api({method, path, body, marketUrl}) {
    if (path.startsWith('/api/refresh')) { marketAt = 0; await market(marketUrl).catch(console.error); }
    const [status, text] = JSON.parse(bridge.handle(method, path, body || ''));
    if (method !== 'GET') await keep();
    setTimeout(pump, 30);
    return {status, text};
  },
  async takeOver({text}) { const r = JSON.parse(bridge.take_over(text)); await keep(); return r; },
  async mark() { return bridge.mine(); },
  async count() { return bridge.entries(); },
  async asof() { return bridge.asof() || null; },
  // what a backup holds, and what the app holds now
  async look({bytes, day}) {
    const now = JSON.parse(bridge.look('/lab/data/portfolio.db'));
    if (!bytes && !day) return [[], now];
    const b = day ? await kv('readonly', k => k.get(day)) : bytes;
    if (!b || new TextDecoder().decode(b.subarray(0, 15)) !== 'SQLite format 3') throw new Error('This is not a backup file of Portfolio Lab. Nothing was changed.');
    py.FS.writeFile('/tmp/check.db', b);
    if (!bridge.check_db('/tmp/check.db')) throw new Error('This is not a backup file of Portfolio Lab. Nothing was changed.');
    return [JSON.parse(bridge.look('/tmp/check.db')), now];
  },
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
onmessage = ({data}) => {
  const reads = data.do === 'api' && data.method === 'GET';      // reading may wait for another site without stopping what comes after it
  const run = async () => { try { postMessage({id: data.id, ok: await (reads ? question(data.path) : todo[data.do](data))}); } catch (e) { console.error(e); postMessage({id: data.id, error: String(e.message || e).split('\n').filter(Boolean).pop()}); } };
  if (reads) line.then(run); else line = line.then(run);
};
