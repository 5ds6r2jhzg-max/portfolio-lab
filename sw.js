const C = 'portfolio-lab-9137b0edf5', FILES = 'pl-files-9137b0edf5', PY = 'pl-python-314.0.8', OWN = ['./', 'index.html', 'loader.js', 'worker.js', 'app.bin', 'simple.html', 'manifest.json', 'icon.png'];
const base = new URL('./', location.href).href;
addEventListener('install', e => e.waitUntil(caches.open(C).then(c => c.addAll(OWN.map(u => new Request(u, {cache: 'reload'})))).then(async () => { if (!await caches.has('pl-waits')) await skipWaiting(); })));
// A new version waits until the page asks for it: taking over by itself would remove the files of the page that is open. ("pl-waits" is made by a page that knows how to ask.)
addEventListener('message', e => { if (e.data === 'go') skipWaiting(); });
addEventListener('activate', e => e.waitUntil(caches.keys().then(k => Promise.all(k.filter(x => /^(portfolio-lab-|pl-files-|pl-python-)/.test(x) && ![C, FILES, PY].includes(x)).map(x => caches.delete(x)))).then(() => clients.claim())));
const from = async (name, req) => (await caches.open(name)).match(req, {ignoreSearch: true});
async function logo(u) {
  const r = await from(FILES, base + 'logos.json'), site = r && (await r.json())[u.searchParams.get('symbol')];
  if (!site) return new Response(null, {status: 404});
  return fetch(`https://www.google.com/s2/favicons?domain=${site}&sz=128`, {mode: 'no-cors'}).catch(() => new Response(null, {status: 404}));
}
addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET') return;
  if (u.origin === location.origin && u.pathname === '/api/logo') return e.respondWith(logo(u));
  if (u.href.startsWith('https://cdn.jsdelivr.net/pyodide/')) return e.respondWith((async () => { const c = await caches.open(PY), hit = await c.match(u.href); if (hit) return hit; const r = await fetch(u.href, {mode: 'cors', credentials: 'omit'}); if (r.ok) await c.put(u.href, r.clone()); return r; })());
  if (!u.href.startsWith(base)) return;
  if (u.href.startsWith(base + 'static/')) return e.respondWith(from(FILES, e.request).then(r => r || new Response('missing', {status: 404})));
  if (/\/(market|live)\.json$/.test(u.pathname)) return;
  e.respondWith(from(C, e.request).then(r => r || fetch(e.request)));
});
