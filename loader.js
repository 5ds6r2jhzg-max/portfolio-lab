const $ = i => document.getElementById(i), base = new URL('./', location.href.split('#')[0]).href;
const VER = document.documentElement.dataset.ver, FILES = 'pl-files-' + VER;
const m = location.hostname.match(/^([\w-]+)\.github\.io$/), repo = location.pathname.split('/')[1];
const marketUrl = m && repo ? `https://raw.githubusercontent.com/${m[1]}/${repo}/data/market.json` : base + 'market.json';
const liveUrl = marketUrl.replace('/data/market.json', '/live/live.json').replace(base + 'market.json', base + 'live.json');
const fail = t => { $('msg').textContent = t; $('bar').hidden = true; $('simple').hidden = false; };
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
  const r = await fetch('app.bin'); if (!r.ok) throw new Error('The file app.bin is missing on GitHub.');
  const b = new Uint8Array(await r.arrayBuffer());
  const k = await key().catch(() => null);
  if (k) try { return await open(k, b); } catch {}
  $('bar').hidden = true; $('lock').hidden = false; $('msg').textContent = 'The program is stored encrypted. The password is needed once on each device.'; $('pass').focus();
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
  memo('pl-backup', {mark, at: Date.now()}); remind();
  return true;
}
const DAY = 864e5;
async function remind() {
  const place = document.querySelector('#tells'); if (!place) return;
  const mark = document.body.classList.contains('guest') ? '' : await ask('mark').catch(() => ''), last = memo('pl-backup'), old = document.getElementById('bk');
  const due = mark && last?.mark !== mark && (!last || Date.now() - last.at > 3 * DAY) && Date.now() > (memo('pl-backup-later') || 0);
  if (!due) return old?.remove();
  if (old) return;
  const d = document.createElement('div'); d.id = 'bk'; d.className = 'owner'; d.setAttribute('role', 'status');
  d.innerHTML = `<p><b>${last ? 'New entries since the last backup file' : 'No backup file yet'}</b> ${last ? `of ${new Date(last.at).toLocaleDateString('en-GB', {day: 'numeric', month: 'long'})}.` : ''} The portfolio is stored only on this device and is lost if the app is removed.</p><span><button class="btn primary" id="bk-save">Save a backup file</button> <button class="btn ghost" id="bk-later">Later</button></span>`;
  place.prepend(d);
  d.querySelector('#bk-save').onclick = () => saveFile().catch(console.error);
  d.querySelector('#bk-later').onclick = () => { memo('pl-backup-later', Date.now() + 3 * DAY); d.remove(); };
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
  const twice = (b, t) => { if (b.dataset.sure) return true; b.dataset.sure = 1; b.textContent = t; return false; };
  q('#c-close').onclick = () => { d.close(); d.remove(); };
  const last = memo('pl-backup');
  if (last) q('#c-save').parentElement.insertAdjacentHTML('beforeend', ` <small>Last file: ${new Date(last.at).toLocaleDateString('en-GB', {day: 'numeric', month: 'long', year: 'numeric'})}</small>`);
  q('#c-save').onclick = async () => { if (await saveFile()) say('Saved. Keep the file outside this device too, for example in iCloud Drive.'); };
  q('#c-file').onchange = async e => {
    const f = e.target.files[0]; if (!f) return; say('Reading…');
    try {
      const b = new Uint8Array(await f.arrayBuffer());
      if (b[0] === 123) { say(report(await ask('takeOver', {text: new TextDecoder().decode(b)})) + '\nThe page reloads in a few seconds.'); return setTimeout(() => location.reload(), 6000); }
      if (!window.confirmed) { window.confirmed = 1; say('This replaces everything in the app. Choose the file again to confirm.'); e.target.value = ''; return; }
      await ask('restore', {bytes: b}); location.reload();
    } catch (x) { say(x.message); }
  };
  if (q('#c-back')) q('#c-back').onclick = async e => { if (twice(e.target, 'Confirm: replace what is there now')) { await ask('restore', {day: q('#c-day').value}); location.reload(); } };
}

let looking = false;
async function live() {
  if (looking || document.hidden) return; looking = true;
  try {
    const [changed, at] = await ask('live', {liveUrl}), el = document.getElementById('live-status');
    if (at) {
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
    await navigator.serviceWorker.register('sw.js'); await navigator.serviceWorker.ready;
    if (!navigator.serviceWorker.controller) await Promise.race([new Promise(ok => navigator.serviceWorker.addEventListener('controllerchange', ok, {once: true})), new Promise(ok => setTimeout(ok, 4000))]);
    if (!navigator.serviceWorker.controller) { if (!sessionStorage.again) { sessionStorage.again = 1; return location.reload(); } return fail('The app could not start. Close it fully and open it again.'); }
    delete sessionStorage.again;
    navigator.storage?.persist?.();
    let readyNow; const ready1 = new Promise(ok => readyNow = ok);
    worker = new Worker('worker.js', {type: 'module'});          // starts loading Python right away
    worker.onmessage = ({data}) => { if (data.ready) return readyNow(); if (data.progress) { $('msg') && $('lock').hidden && ($('msg').textContent = data.progress + '…', $('fill').style.width = data.part * 18 + '%'); return; } const w = wait[data.id]; delete wait[data.id]; data.error ? w[1](new Error(data.error)) : w[0](data.ok); };
    worker.onerror = e => fail('The app stopped: ' + (e.message || 'unknown error'));
    const bundle = await unlock();
    const s = await ask('start', {bundle, files: FILES, base}, [bundle]);
    let note = '';
    const old = s.empty && !localStorage.getItem('pl-taken') && oldStores();
    if (old && s.market) { $('msg').textContent = 'Taking over the portfolio of the earlier app…'; const r = await ask('takeOver', {text: old}); note = report(r); if (r.some(p => p.entered)) localStorage.setItem('pl-taken', 1); }
    else if (old) note = 'The portfolio of the earlier app is waiting. It is taken over once GitHub has made the price file: see the action Market data.';
    else if (s.empty) note = 'No portfolio yet. Open a backup file here, or close this and use + next to Portfolios.';
    document.open(); document.write(s.html); document.close();
    const ready = () => { const b = document.getElementById('btn-copy'); if (!b) return setTimeout(ready, 100); b.onclick = () => backupPanel(); if (note) backupPanel(note); ready1.then(live); setInterval(live, 60000); ready1.then(remind); setInterval(remind, 60000); addEventListener('hashchange', () => setTimeout(remind, 1500)); document.addEventListener('visibilitychange', live); }; ready();
  } catch (e) { console.error(e); fail(e.message || String(e)); }
})();
