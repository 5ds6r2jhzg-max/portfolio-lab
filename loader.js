const $ = i => document.getElementById(i), base = new URL('./', location.href.split('#')[0]).href;
const VER = document.documentElement.dataset.ver, FILES = 'pl-files-' + VER;
const m = location.hostname.match(/^([\w-]+)\.github\.io$/), repo = location.pathname.split('/')[1];
const marketUrl = m && repo ? `https://raw.githubusercontent.com/${m[1]}/${repo}/data/market.json` : base + 'market.json';
const liveUrl = marketUrl.replace('/data/market.json', '/live/live.json').replace(base + 'market.json', base + 'live.json');
// What went wrong in plain words; the technical text stays under "Details"
const fail = (t, why = '') => {
  if (!$('msg')) return tell('broke', '<b>The app stopped working.</b> Everything entered up to now is stored.', [['Load again', () => location.reload()]]);
  $('msg').textContent = t; $('bar').hidden = true; $('simple').hidden = false; $('why').textContent = why; $('why').parentElement.hidden = !why; $('retry').onclick = () => location.reload();
};
const plainly = e => /fetch|network|load failed|timed? ?out|import/i.test(e.message || e) || !navigator.onLine ? 'The download did not finish. Check the connection and try again.' : 'The app could not start. Everything entered before is still stored on this device.';
let worker, n = 0; const wait = {};
const ask = (what, x = {}, transfer = []) => new Promise((ok, no) => { wait[++n] = [ok, no]; worker.postMessage({id: n, do: what, marketUrl, ...x}, transfer); });

/* ---------- unlocking ---------- */
const store = new Promise((ok, no) => { const r = indexedDB.open('portfolio-lab-key', 1); r.onupgradeneeded = () => r.result.createObjectStore('k'); r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); });
const key = async v => { const t = (await store).transaction('k', v ? 'readwrite' : 'readonly'), q = v ? t.objectStore('k').put(v, 'key') : t.objectStore('k').get('key'); return new Promise((ok, no) => { t.oncomplete = () => ok(q.result); t.onerror = () => no(t.error); }); };
async function derive(pass, salt) {
  const raw = await crypto.subtle.importKey('raw', new TextEncoder().encode(pass.toUpperCase().replace(/[^A-Z0-9]/g, '')), 'PBKDF2', false, ['deriveKey']);
  return crypto.subtle.deriveKey({name: 'PBKDF2', hash: 'SHA-256', salt, iterations: 300000}, raw, {name: 'AES-GCM', length: 256}, false, ['decrypt']);
}
const open = (k, b) => crypto.subtle.decrypt({name: 'AES-GCM', iv: b.subarray(16, 28)}, k, b.subarray(28));
async function unlock() {
  const r = await fetch('app.bin'); if (!r.ok) throw new Error('fetch app.bin: ' + r.status);
  const b = new Uint8Array(await r.arrayBuffer());
  const k = await key().catch(() => null);
  if (k) try { return await open(k, b); } catch {}
  $('bar').hidden = true; $('lock').hidden = false; $('msg').textContent = 'The program is stored encrypted. The password is needed once on each device.'; $('pass').focus();
  $('eye').onclick = () => { const see = $('pass').type === 'password'; $('pass').type = see ? 'text' : 'password'; $('eye').textContent = see ? 'Hide' : 'Show'; $('eye').setAttribute('aria-pressed', see); $('pass').focus(); };
  return new Promise(ok => { $('lock').onsubmit = async e => {
    e.preventDefault(); $('msg').textContent = 'Checking…';
    try { const kk = await derive($('pass').value, b.subarray(0, 16)), x = await open(kk, b); await key(kk).catch(() => {}); $('lock').hidden = true; $('bar').hidden = false; ok(x); }
    catch { $('msg').textContent = 'That password is not right.'; }
  }; });
}

/* ---------- what the page needs from a server ---------- */
const real = window.fetch.bind(window);
window.fetch = async (u, o = {}) => {
  if (typeof u !== 'string' || !u.startsWith('/api/')) return real(u, o);
  const r = await ask('api', {method: o.method || 'GET', path: u, body: o.body});
  return new Response(r.status === 204 ? null : r.text, {status: r.status, headers: {'Content-Type': 'application/json'}});
};
const oldStores = () => { try {
  const list = JSON.parse(localStorage.getItem('portfolio-lab-list')) || [{id: '', name: 'Main portfolio'}], stores = {};
  list.forEach(p => { const s = localStorage.getItem('portfolio-lab' + (p.id && ':' + p.id)); if (s) stores[p.id] = JSON.parse(s); });
  return Object.values(stores).some(s => Object.keys(s).some(k => k.startsWith('holdings/'))) ? JSON.stringify({list, stores}) : null;
} catch { return null; } };
const report = r => r.map(p => `${p.name}: ${p.entered} trades entered.${p.left.length ? ' Left out or to check: ' + p.left.join('; ') + '.' : ''}`).join('\n') || 'Nothing was found to enter.';

// ---- the backup file: what was entered lives only on this device, so the page says when a file is due
const memo = (k, v) => { try { if (v === undefined) return JSON.parse(localStorage.getItem(k)); localStorage.setItem(k, JSON.stringify(v)); } catch { return null; } };
async function saveFile() {
  const mark = await ask('mark'), f = new File([await ask('copy')], `Portfolio Lab ${new Date().toLocaleDateString('sv')}.db`, {type: 'application/octet-stream'});
  let done = false;
  try { if (navigator.canShare?.({files: [f]})) { await navigator.share({files: [f]}); done = true; } } catch (e) { if (e.name === 'AbortError') return false; }
  if (!done) { const a = document.createElement('a'); a.href = URL.createObjectURL(f); a.download = f.name; a.click(); }
  memo('pl-backup', {mark, at: Date.now(), n: await ask('count')}); remind(); status();
  return true;
}
const DAY = 864e5;
async function remind() {
  const place = document.querySelector('#tells'); if (!place) return;
  const mark = document.body.classList.contains('guest') ? '' : await ask('mark').catch(() => ''), last = memo('pl-backup'), old = document.getElementById('bk');
  const many = mark && last && Math.abs(await ask('count') - (last.n ?? 0)) >= 12;       // a dozen new entries do not wait for three days
  const due = mark && last?.mark !== mark && (!last || many || Date.now() - last.at > 3 * DAY) && Date.now() > (memo('pl-backup-later') || 0);
  if (!due) return old?.remove();
  if (old) return;
  const d = document.createElement('div'); d.id = 'bk'; d.className = 'owner'; d.setAttribute('role', 'status');
  d.innerHTML = `<p><b>${last ? 'New entries since the last backup file' : 'No backup file yet'}</b> ${last ? `of ${new Date(last.at).toLocaleDateString('en-GB', {day: 'numeric', month: 'long'})}.` : ''} The portfolio is stored only on this device and is lost if the app is removed.</p><span><button class="btn primary" id="bk-save">Save a backup file</button> <button class="btn ghost" id="bk-later">Later</button></span>`;
  place.prepend(d);
  d.querySelector('#bk-save').onclick = () => saveFile().catch(console.error);
  d.querySelector('#bk-later').onclick = () => { memo('pl-backup-later', Date.now() + 3 * DAY); d.remove(); };
}
// ---- a message above the page
function tell(id, html, buttons) {
  const place = document.querySelector('#tells'); if (!place || $(id)) return;
  const d = document.createElement('div'); d.id = id; d.className = 'tell'; d.setAttribute('role', 'status'); d.innerHTML = `<p>${html}</p><span></span>`;
  buttons.forEach(([t, f], i) => { const b = document.createElement('button'); b.className = i ? 'btn ghost' : 'btn primary'; b.textContent = t; b.onclick = () => f(d, b); d.lastChild.append(b); });
  place.prepend(d);
}

// ---- a new version waits until it is asked for, so that nothing being typed is lost
let reg, laterUntil = 0;
const takeNew = () => new Promise(ok => { navigator.serviceWorker.addEventListener('controllerchange', () => ok(true), {once: true}); setTimeout(ok, 6000); reg.waiting?.postMessage('go'); });
function offerNew() {
  if (!reg?.waiting || !navigator.serviceWorker.controller || Date.now() < laterUntil) return;
  tell('newer', '<b>A new version is ready.</b> The page loads again with it; a form that is still open has to be saved first.', [
    ['Load the new version', async (d, b) => { b.disabled = true; b.textContent = 'Loading…'; await takeNew(); location.reload(); }],
    ['Later', d => { laterUntil = Date.now() + 4 * 36e5; d.remove(); }]]);
}
function watchNew() {
  reg.addEventListener('updatefound', () => { const w = reg.installing; w?.addEventListener('statechange', () => { if (w.state === 'installed') offerNew(); }); });
  offerNew();
  let asked = Date.now();
  const look = () => { if (!document.hidden && Date.now() - asked > 18e5) { asked = Date.now(); reg.update().catch(() => {}); } offerNew(); };
  setInterval(look, 60000); document.addEventListener('visibilitychange', look);
}

// ---- one line above every page: how old the prices are, and when the last backup file was saved
let priceAt = 0;
const clock = d => d.toLocaleTimeString('en-GB', {hour: '2-digit', minute: '2-digit'}), dayName = (d, long) => { const n = new Date(), y = new Date(n - DAY); return d.toDateString() === n.toDateString() ? 'today' : d.toDateString() === y.toDateString() ? 'yesterday' : d.toLocaleDateString('en-GB', {day: 'numeric', month: 'short', ...(long && d.getFullYear() !== n.getFullYear() ? {year: 'numeric'} : {})}); };
async function status() {
  const col = document.querySelector('#col'); if (!col) return;
  let s = $('state');
  if (!s) { s = document.createElement('div'); s.id = 'state'; s.innerHTML = '<span id="st-p" role="status"></span><button id="st-b" class="owner"></button>'; col.prepend(s); $('st-b').onclick = () => backupPanel(); }
  const asof = await ask('asof').catch(() => null), at = priceAt && new Date(priceAt * 1000), today = at && at.toDateString() === new Date().toDateString();
  const fresh = today && Date.now() - at < 45 * 60000, prices = !asof ? 'No prices yet' : today ? `Latest price today, ${clock(at)}` : `Closing prices of ${dayName(new Date(asof + 'T12:00'), true)}`;
  const [kind, text] = !navigator.onLine ? ['off', `Offline · entries can still be made · ${prices}`] : fresh ? ['live', `Live · ${clock(at)}`] : ['old', prices];
  const p = $('st-p'); if (p.textContent !== text) p.textContent = text;
  s.dataset.kind = kind; p.title = kind === 'live' ? 'Looked up about every 15 minutes while exchanges are open. The source can be another 15 minutes late.' : '';
  const last = memo('pl-backup'), mark = await ask('mark').catch(() => '');
  $('st-b').hidden = !mark; $('st-b').textContent = last ? `Last backup file: ${dayName(new Date(last.at), true)}, ${clock(new Date(last.at))}${last.mark === mark ? '' : ' · newer entries not in it'}` : 'No backup file yet';
}

// ---- replacing everything: first shows what the file holds and what it replaces
const dialog = (id, html) => { const d = document.createElement('dialog'); d.id = id; d.className = 'lab-copy'; d.innerHTML = html; document.body.append(d); d.addEventListener('close', () => d.remove()); d.showModal(); return d; };
const safe = t => String(t).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'})[c]);
const day = d => new Date(d + 'T12:00').toLocaleDateString('en-GB', {day: 'numeric', month: 'long', year: 'numeric'});
const inside = l => l.length ? `<ul>${l.map(p => `<li><b>${safe(p.name)}</b>: ${p.trades} ${p.trades === 1 ? 'trade' : 'trades'}${p.last ? `, the latest of ${day(p.last)}` : ''}</li>`).join('')}</ul>` : '<p>No portfolio.</p>';
async function replaceWith(what, title) {
  const [then, now] = await ask('look', what);
  const d = dialog('swap', `<h2>Restore this backup?</h2><p>${safe(title)}</p><h3>In the backup</h3>${inside(then)}<h3>In the app now, replaced by it</h3>${inside(now)}
    <p>${now.length ? 'Entries made after the backup disappear from the app. The state of now is kept under “Go back to a day” as the copy of today.' : 'Nothing is lost: the app is still empty.'}</p><p id="c-msg" role="status"></p>
    <p><button class="btn primary" id="s-yes">${now.length ? 'Replace everything' : 'Restore'}</button> <button class="btn" id="s-no">Cancel</button></p>`);
  d.querySelector('#s-no').onclick = () => d.close();
  d.querySelector('#s-yes').onclick = async e => { e.target.disabled = true; try { await ask('restore', what); location.reload(); } catch (x) { d.querySelector('#c-msg').textContent = x.message; e.target.disabled = false; } };
}
async function openFile(f, say) {
  say('Reading…');
  try {
    const b = new Uint8Array(await f.arrayBuffer());
    if (b[0] === 123) { say(report(await ask('takeOver', {text: new TextDecoder().decode(b)})) + '\nThe page reloads in a few seconds.'); return setTimeout(() => location.reload(), 6000); }
    await replaceWith({bytes: b}, `${f.name}, file of ${new Date(f.lastModified).toLocaleDateString('en-GB', {day: 'numeric', month: 'long', year: 'numeric'})}`); say('');
  } catch (x) { say(x.message); }
}

// ---- the first start
const DEMO = 'Demo with made-up trades';
async function demo() {
  const j = async (p, o) => { const r = await fetch(p, o && {method: 'POST', body: JSON.stringify(o)}); if (!r.ok) throw new Error((await r.json()).detail || 'The demo could not be made.'); return r.json(); };
  const {id} = await j('/api/portfolios', {name: DEMO, kind: 'virtual', currency: 'EUR', starting_capital: 10000, start_date: '2025-01-02'});
  for (const [symbol, date, sum] of [['VWCE.DE', '2025-01-03', 4000], ['XGLE.DE', '2025-01-03', 2000], ['ENI.MI', '2025-02-03', 1000], ['NVDA', '2025-04-10', 1200], ['EEM', '2025-06-10', 800]]) {
    const h = await j(`/api/research/history?symbol=${symbol}`), i = h.dates.findIndex(d => d >= date); if (i < 0) continue;
    await j(`/api/portfolios/${id}/transactions`, {date: h.dates[i], type: 'BUY', symbol, currency: h.currency, quantity: Math.max(1, Math.round(sum / h.close[i])), price: +h.close[i].toFixed(4), fees: 1});
  }
  location.hash = '#/'; location.reload();
}
function welcome() {
  const d = dialog('welcome', `<h2>Welcome to Portfolio Lab</h2><p>Follows investments and shows what is inside them: companies, countries, currencies and risks.</p><p>Everything entered is stored only on this device. There is no account.</p><p id="c-msg" role="status"></p>
    <div class="ways"><button class="btn primary" id="w-new"><b>Create a portfolio</b><span>A name first, then the trades</span></button>
    <label class="btn" id="w-open"><b>Open a backup file</b><span>From another device or an earlier installation</span><input type="file" id="w-file"></label>
    <button class="btn" id="w-demo"><b>Look at a demo</b><span>Made-up trades, removed with one tap</span></button></div><p><button class="btn ghost" id="w-no">Close</button></p>`);
  const q = s => d.querySelector(s), say = t => q('#c-msg').textContent = t;
  q('#w-no').onclick = () => d.close();
  q('#w-new').onclick = () => { d.close(); $('new-portfolio').click(); };
  q('#w-file').onchange = e => { const f = e.target.files[0]; if (f) openFile(f, say); e.target.value = ''; };
  q('#w-demo').onclick = async e => { const b = e.currentTarget; b.disabled = true; say('Making the demo…'); try { await demo(); } catch (x) { say(x.message); b.disabled = false; } };
}
async function demoNote() {
  const l = await ask('look', {}).then(x => x[1]).catch(() => []), p = l.find(x => x.name === DEMO);
  if (p) tell('demo', '<b>This is a demo.</b> Its trades are made up.', [['Remove the demo', async (d, b) => { b.disabled = true; await fetch('/api/portfolios/' + p.id, {method: 'DELETE'}); location.hash = '#/'; location.reload(); }]]);
}
async function backupPanel(note) {
  const d = document.createElement('dialog'); d.id = 'copy'; d.className = 'lab-copy';
  const days = await ask('days');
  d.innerHTML = `<h2>Backup</h2><p id="c-msg" role="status"></p><p>All data stays on this device. A copy of each of the last 7 days of use is kept here too. A file saved elsewhere also survives when the app is removed.</p>
    <p><button class="btn" id="c-save">Save a backup file</button></p>
    <p><label>Open a backup file<br><input type="file" id="c-file"></label></p>
    ${days.length ? `<p><label>Go back to a day<br><select id="c-day">${days.map(x => `<option value="${x}">${x.slice(4)}</option>`).join('')}</select></label> <button class="btn" id="c-back">Go back</button></p>` : ''}
    <p><button class="btn" id="c-close">Close</button></p>`;
  document.body.append(d); d.showModal(); d.querySelector('#c-msg').textContent = note || '';
  const say = t => d.querySelector('#c-msg').textContent = t, q = s => d.querySelector(s);
  q('#c-close').onclick = () => { d.close(); d.remove(); };
  const last = memo('pl-backup');
  if (last) q('#c-save').parentElement.insertAdjacentHTML('beforeend', ` <small>Last file: ${new Date(last.at).toLocaleDateString('en-GB', {day: 'numeric', month: 'long', year: 'numeric'})}</small>`);
  q('#c-save').onclick = async () => { if (await saveFile()) say('Saved. Keep the file outside this device too, for example in iCloud Drive.'); };
  q('#c-file').onchange = e => { const f = e.target.files[0]; if (f) openFile(f, say); e.target.value = ''; };
  if (q('#c-back')) q('#c-back').onclick = () => { const x = q('#c-day').value; replaceWith({day: x}, `The copy kept on this device on ${day(x.slice(4))}`).catch(e => say(e.message)); };
}

let looking = false;
async function live() {
  if (looking || document.hidden) return; looking = true;
  try {
    const [changed, at] = await ask('live', {liveUrl}), el = document.getElementById('live-status');
    if (at) {
      priceAt = at; status();
      window.plTime = asof => { const d = new Date(at * 1000); return d.toLocaleDateString('sv') === asof ? ` at ${d.toLocaleTimeString('en-GB', {hour: '2-digit', minute: '2-digit'})}` : ''; };
      if (changed === 0) { const t = document.getElementById('price-time'); if (t) t.textContent = plTime(t.dataset.day); }
    }
    if (el && at) { const d = new Date(at * 1000), same = d.toDateString() === new Date().toDateString();
      el.textContent = `Latest price: ${same ? '' : d.toLocaleDateString('en-GB', {day: 'numeric', month: 'short'}) + ', '}${d.toLocaleTimeString('en-GB', {hour: '2-digit', minute: '2-digit'})}`; }
    if (changed) dispatchEvent(new Event('pl-live'));
  } catch {} finally { looking = false; }
}
(async () => {
  try {
    if (!('serviceWorker' in navigator)) return fail('This browser cannot run the app.');
    if (navigator.locks && !await new Promise(ok => navigator.locks.request('portfolio-lab', {ifAvailable: true}, l => { ok(!!l); return l ? new Promise(() => {}) : null; }))) return fail('The app is already open in another tab. Close that one and reload.');
    reg = await navigator.serviceWorker.register('sw.js'); 
    // a first download that breaks off would otherwise be waited for without end
    await Promise.race([navigator.serviceWorker.ready, new Promise((_, no) => { const w = reg.installing; if (w && !reg.active) w.addEventListener('statechange', () => { if (w.state === 'redundant') no(new Error('fetch: the files of the app did not arrive')); }); })]);
    await caches.open('pl-waits');
    // at the start nothing is being typed yet: a version that is waiting is taken at once
    if (reg.waiting && navigator.serviceWorker.controller && !sessionStorage.fresh) { sessionStorage.fresh = 1; if (await takeNew()) return location.reload(); }
    delete sessionStorage.fresh;
    if (!navigator.serviceWorker.controller) await Promise.race([new Promise(ok => navigator.serviceWorker.addEventListener('controllerchange', ok, {once: true})), new Promise(ok => setTimeout(ok, 4000))]);
    if (!navigator.serviceWorker.controller) { if (!sessionStorage.again) { sessionStorage.again = 1; return location.reload(); } return fail('The app could not start. Close it fully and open it again.'); }
    delete sessionStorage.again;
    navigator.storage?.persist?.();
    let readyNow; const ready1 = new Promise(ok => readyNow = ok);
    worker = new Worker('worker.js', {type: 'module'});          // starts loading Python right away
    worker.onmessage = ({data}) => { if (data.ready) return readyNow(); if (data.progress) { $('msg') && $('lock').hidden && ($('msg').textContent = data.progress + '…', $('fill').style.width = data.part * 18 + '%'); return; } const w = wait[data.id]; delete wait[data.id]; data.error ? w[1](new Error(data.error)) : w[0](data.ok); };
    worker.onerror = e => fail('The app stopped working. Everything entered before is still stored on this device.', e.message || 'unknown error');
    const bundle = await unlock();
    const s = await ask('start', {bundle, files: FILES, base}, [bundle]);
    let note = '';
    const old = s.empty && !localStorage.getItem('pl-taken') && oldStores();
    if (old && s.market) { $('msg').textContent = 'Taking over the portfolio of the earlier app…'; const r = await ask('takeOver', {text: old}); note = report(r); if (r.some(p => p.entered)) localStorage.setItem('pl-taken', 1); }
    else if (old) note = 'The portfolio of the earlier app is waiting. It is taken over once GitHub has made the price file: see the action Market data.';
    document.open(); document.write(s.html); document.close();
    const ready = () => { const b = document.getElementById('btn-copy'); if (!b) return setTimeout(ready, 100); b.onclick = () => backupPanel(); if (note) backupPanel(note); else if (s.empty) welcome(); demoNote(); watchNew(); status(); setInterval(status, 60000); ['online', 'offline', 'pl-live', 'hashchange'].forEach(x => addEventListener(x, () => setTimeout(status, 300))); ready1.then(live); setInterval(live, 60000); ready1.then(remind); setInterval(remind, 60000); addEventListener('hashchange', () => setTimeout(remind, 1500)); document.addEventListener('visibilitychange', live); }; ready();
  } catch (e) { console.error(e); fail(plainly(e), e.message || String(e)); }
})();
