/* ---------- the language: English as written, or Italian laid over it from web/static/it.json ----------
   Texts are looked up where they appear on the page: whole, or as a pattern in which {} stands for a name, a number or a date.
   What the dictionary does not know stays English. Switching back puts the original text in again. */
const Lang = (() => {
  const KEY = 'pl-lang', MON = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];
  const LONG = ['gennaio', 'febbraio', 'marzo', 'aprile', 'maggio', 'giugno', 'luglio', 'agosto', 'settembre', 'ottobre', 'novembre', 'dicembre'];
  const MONTHS = '(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)';
  const DATE = new RegExp(`^(\\d{1,2} )?${MONTHS}( \\d{4})?$`), DATES = new RegExp(`\\b(\\d{1,2}) ${MONTHS}\\b`, 'g'), BOND = new RegExp(`^(.+?)( [\\d.,]+%)? ${MONTHS} (\\d{4})$`);
  const month = m => { const l = LONG[MON.indexOf(m.slice(0, 3).toLowerCase())]; return m.length > 3 ? l : l.slice(0, 3); };
  const SMALL = new Set(['on', 'in', 'and', 'or', 'of', 'by', 'with', 'at', 'from', 'to', 'for', 'the', 'back', 'about', 'hold', 'buy', 'sell', 'inside']);
  const APART = '.stories, .paper, .msg, ul.news, .ev-day li, .fresh li span, .src, [data-as-is], script, style, textarea, [contenteditable]';      // headlines, and what Claude or the Atlas wrote
  let now = 'en', words = new Map(), only = new Map(), rules = [], kept = new Set(), known = new Map(), full = false;
  try { now = localStorage.getItem(KEY) === 'it' ? 'it' : 'en'; } catch {}

  const clean = s => s.replace(/[.*+?^$()|[\]\\{}]/g, '\\$&');
  function fill(d) {
    for (const [k, v] of Object.entries(d)) {
      if (k[0] === '@') { only.set(k.slice(1), v); continue; }
      if (!k.includes('{}')) { words.set(k, v); continue; }
      const parts = k.split('{}'), lit = parts.join('');
      rules.push({re: new RegExp('^' + parts.map(clean).join('([\\s\\S]*?)') + '$'), size: lit.length, piece: parts.reduce((a, b) => b.length > a.length ? b : a, ''), to: v,
        weak: lit.replace(/[^a-z]/gi, '').length < 5 && !/[:;(×]/.test(lit) && !(lit.includes(',') && !/[a-z]/i.test(lit))});        // "{} of {}" would also fit a name: then every part has to be known
    }
    rules.sort((a, b) => b.size - a.size); known.clear();
  }
  const number = s => /^[\s\d.,+−%€$£×()\/-]*((Mln|Mld|Bln|km²|bn|tn)?\s*([A-Z]{3}|[€$£])?)$/.test(s);
  // null: not known
  function core(s, deep = 0) {
    if (words.has(s)) return words.get(s);
    if (kept.has(s)) return s;
    const d = DATE.exec(s);
    if (d) return `${d[1] || ''}${month(d[2])}${d[3] || ''}`;
    if (number(s)) return s;
    const bond = BOND.exec(s);                             // Italy 4% Oct 2036
    if (bond) { const x = core(bond[1], deep + 1); if (x != null) return `${x}${(bond[2] || '').replace('.', ',')} ${month(bond[3])} ${bond[4]}`; }
    if (deep > 3 || s.length > 1500) return null;
    for (const r of rules) {
      if (r.size > s.length || !s.includes(r.piece)) continue;
      const m = r.re.exec(s); if (!m) continue;
      const said = m.slice(1).map(x => { const t = x.trim(); return t ? core(t, deep + 1) : ''; });
      if (r.weak && said.some(x => x == null)) continue;
      if (said.some((x, i) => x == null && m[i + 1].length > 60 + 2 * r.size)) continue;      // a few words that happen to stand in a long sentence
      const part = i => { const x = m[i + 1]; return x == null ? '' : said[i] == null ? dates(x) : x.replace(x.trim(), () => said[i]); };
      if (!deep && window.plGaps) said.forEach((x, i) => x == null && plGaps.add(m[i + 1].trim()));
      let n = 0;
      return r.to.replace(/\{(\d)\?([^:}]*):([^}]*)\}|\{(\d)?\}/g, (_, c, many, one, i) => c ? (/^(1|una?)$/.test(m[+c].trim()) ? one : many) : part(i ? +i - 1 : n++));
    }
    const tail = /^(.+)(: [+−]?[\d.,]+%?)$/.exec(s) || /^(.*[^\s:\d.,%(+−])( [(+−]?[\d.,]+%?\)?)$/.exec(s);      // United States 37%, France (66), One year: +19%
    if (tail) { const x = core(tail[1], deep + 1); if (x != null) return x + tail[2]; }
    // several things in a row: every part has to be known
    for (const by of ['; ', ', ', /(?<=[.!?]) (?=[A-Z])/]) {
      const l = s.split(by); if (l.length < 2) continue;
      const got = l.map(x => core(x, deep + 1));
      if (got.every(x => x != null)) return got.join(typeof by === 'string' ? by : ' ');
    }
    if (!deep) window.plGaps?.add(s);                      // tests/italian.py reads these
    return null;
  }
  const dates = s => s.length < 70 ? s.replace(DATES, (_, d, m) => `${d} ${month(m)}`) : s;
  function text(s, title) {
    const t = s.trim(); if (!t || !/[A-Za-z]/.test(t) && !words.has(t)) return s;
    if (title && only.has(t)) return only.get(t);
    let x = known.get(t);
    if (x === undefined) { x = core(t.replace(/\s+/g, ' ')) ?? dates(t); if (known.size > 20000) known.clear(); known.set(t, x); }
    return x === t ? s : s.replace(t, () => x);
  }

  const was = new WeakMap(), ATTR = ['title', 'aria-label', 'placeholder'];       // node → [the original, what was put there]
  function node(n) {
    const p = n.parentElement; if (!p || !n.nodeValue.trim() || p.closest(APART)) return;
    const w = was.get(n), s = w && w[1] === n.nodeValue ? w[0] : n.nodeValue, t = s.trim();
    let x = now === 'it' ? text(s) : s;
    // "and" between two sentences that stay English stays English too
    if (x !== s && SMALL.has(t) && [...p.childNodes].some(o => o !== n && o.nodeType === 3 && o.nodeValue.trim().length > 25 && (was.get(o)?.[0] ?? o.nodeValue) === o.nodeValue && text(o.nodeValue) === o.nodeValue)) x = s;
    if (x === n.nodeValue) return;
    if (p.tagName === 'OPTION' && !p.hasAttribute('value')) p.value = s.trim();
    was.set(n, [s, x]); n.nodeValue = x;
  }
  const attrs = new WeakMap();
  function attr(e, a) {
    const v = e.getAttribute(a); if (!v || e.closest('[data-as-is]')) return;
    let m = attrs.get(e); const w = m?.[a], s = w && w[1] === v ? w[0] : v, x = now === 'it' ? text(s, true) : s;
    if (x === v) return;
    if (!m) attrs.set(e, m = {});
    m[a] = [s, x]; e.setAttribute(a, x);
  }
  function walk(root) {
    if (root.nodeType === 3) return node(root);
    if (root.nodeType !== 1 && root.nodeType !== 9) return;
    const w = document.createTreeWalker(root, 5); let n = root;
    do { if (n.nodeType === 3) node(n); else if (n.nodeType === 1) for (const a of ATTR) if (n.hasAttribute(a)) attr(n, a); } while ((n = w.nextNode()));
  }
  const eye = new MutationObserver(l => {
    if (now !== 'it') return;
    for (const r of l) {
      if (r.type === 'childList') for (const n of r.addedNodes) { if (n.isConnected) walk(n); }
      else if (r.type === 'characterData') node(r.target); else attr(r.target, r.attributeName);
    }
  });
  const all = () => { if (!document.documentElement) return; document.documentElement.lang = now; walk(document); };
  const me = {
    get now() { return now; }, text: s => now === 'it' ? text(s) : s, fill,
    numbers: () => now === 'it' ? 'de-DE' : 'en-GB',          // the same signs as in Italy, with a point in 1.234 too
    dates: () => now === 'it' ? 'it-IT' : 'en-GB',
    keep: l => { for (const x of l) if (!words.has(x) && !kept.has(x)) { kept.add(x); known.clear(); } },       // names given to portfolios
    // the whole dictionary comes with the program, after the password
    async load() { if (!full && now === 'it') { fill(await (await fetch('static/data/it.json')).json()); full = true; } },
    watch() { eye.disconnect(); eye.observe(document, {childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTR}); all(); },
    async set(l) { now = l; try { localStorage.setItem(KEY, l); } catch {} if (me.ready) await me.load().catch(console.error); all(); dispatchEvent(new Event('pl-lang')); },
  };
  return me;
})();
window.plLang = Lang;
const FIRST_WORDS = {"Try again": "Riprova", "Details": "Dettagli", "Updating {}…": "Aggiornamento: {}…", "Prices updated": "Prezzi aggiornati", "the world": "il mondo", "Price": "Prezzo", "at {}%": "a {}%", "Market": "Mercato", "What": "Cosa", "Saved": "Salvato", "Name": "Nome", "Close": "Chiudi", "Portfolio": "Portafoglio", "In {}": "In {}", ", the latest of {}": ", il più recente del {}", "Latest prices of {}": "Ultimi prezzi del {}", ", in {}{}{}.{}": ", in {}{}{}.{}", "{}, in {}": "{}, in {}", "Event": "Evento", "From {}": "Da {}", "Year": "Anno", "Open": "In corso", "All {}": "Tutti i {}", "Share": "Quota", "Target": "Bersaglio", "It {} ({}).": "{} ({}).", "Cancel": "Annulla", "With": "Con", "The password only opens the program. The portfolio is stored apart from it on this device: a forgotten password deletes nothing, and the person who shared the app has it.": "La password apre solo il programma. Il portafoglio è salvato a parte su questo dispositivo: dimenticare la password non cancella nulla, e chi ha condiviso l'app la conosce.", "The first start downloads about 25 MB and can take a minute.": "Il primo avvio scarica circa 25 MB e può richiedere un minuto.", "Open the simple version instead": "Apri la versione semplice", "Left": "Linke", "up to {}": "fino al {}", "Every {} days": "Ogni {} giorni", "Looked up": "Controllato", "The app stopped working.": "L'app ha smesso di funzionare.", "Everything entered up to now is stored.": "Tutto ciò che è stato inserito finora è salvato.", "Load again": "Ricarica", "The download did not finish. Check the connection and try again.": "Il download non si è completato. Controllare la connessione e riprovare.", "The app could not start. Everything entered before is still stored on this device.": "L'app non è riuscita ad avviarsi. Tutto ciò che era stato inserito è ancora salvato su questo dispositivo.", "The program is stored encrypted. The password is needed once on each device.": "Il programma è conservato cifrato. La password serve una volta su ogni dispositivo.", "Hide": "Nascondi", "That password is not right.": "La password non è corretta.", "Main portfolio": "Portafoglio principale", "Left out or to check:": "Esclusi o da controllare:", "{}: {} trades entered.{}": "{}: {} operazioni inserite.{}", "Nothing was found to enter.": "Non è stato trovato nulla da inserire.", "New entries since the last backup file": "Nuovi inserimenti dall'ultimo file di backup", "No backup file yet": "Nessun file di backup", "of {}.": "del {}.", "{} The portfolio is stored only on this device and is lost if the app is removed.": "{} Il portafoglio è salvato solo su questo dispositivo e si perde se l'app viene rimossa.", "Save a backup file": "Salva un file di backup", "Later": "Più tardi", "A new version is ready.": "È pronta una nuova versione.", "The page loads again with it; a form that is still open has to be saved first.": "La pagina si ricarica con la nuova versione; un modulo ancora aperto va prima salvato.", "Load the new version": "Carica la nuova versione", "No prices yet": "Nessun prezzo ancora", "Latest price today, {}": "Ultimo prezzo oggi, {}", "Closing prices of {}": "Prezzi di chiusura di {}", "Offline · entries can still be made · {}": "Offline · si possono ancora fare inserimenti · {}", "Live · {}": "In diretta · {}", "Looked up about every 15 minutes while exchanges are open. The source can be another 15 minutes late.": "Controllato circa ogni 15 minuti a borse aperte. La fonte può avere altri 15 minuti di ritardo.", "· newer entries not in it": "· mancano gli ultimi inserimenti", "Last backup file: {}, {}{}": "Ultimo file di backup: {}, {}{}", "No portfolio.": "Nessun portafoglio.", "Entries made after the backup disappear from the app. The state of now is kept under “Go back to a day” as the copy of today.": "Ciò che è stato inserito dopo il backup sparisce dall'app. Lo stato attuale resta in “Torna a un giorno” come copia di oggi.", "Nothing is lost: the app is still empty.": "Non si perde nulla: l'app è ancora vuota.", "Replace everything": "Sostituisci tutto", "Restore": "Ripristina", "Restore this backup?": "Ripristinare questo backup?", "In the backup": "Nel backup", "In the app now, replaced by it": "Ora nell'app, verrà sostituito", "The page reloads in a few seconds.": "La pagina si ricarica tra pochi secondi.", "{}, file of {}": "{}, file del {}", "The demo could not be made.": "Non è stato possibile creare la demo.", "Welcome to Portfolio Lab": "Benvenuto in Portfolio Lab", "Follows investments and shows what is inside them: companies, countries, currencies and risks.": "Segue gli investimenti e mostra cosa contengono: società, Paesi, valute e rischi.", "Everything entered is stored only on this device. There is no account.": "Tutto ciò che viene inserito è salvato solo su questo dispositivo. Non esiste un account.", "Create a portfolio": "Crea un portafoglio", "A name first, then the trades": "Prima un nome, poi le operazioni", "Open a backup file": "Apri un file di backup", "From another device or an earlier installation": "Da un altro dispositivo o da un'installazione precedente", "Look at a demo": "Guarda una demo", "Made-up trades, removed with one tap": "Operazioni inventate, si tolgono con un tocco", "Making the demo…": "Creazione della demo…", "This is a demo.": "Questa è una demo.", "Its trades are made up.": "Le operazioni sono inventate.", "Remove the demo": "Togli la demo", "Go back to a day": "Torna a un giorno", "Go back": "Torna", "All data stays on this device. A copy of each of the last 7 days of use is kept here too. A file saved elsewhere also survives when the app is removed.": "Tutti i dati restano su questo dispositivo. Qui è conservata anche una copia di ciascuno degli ultimi 7 giorni d'uso. Un file salvato altrove sopravvive anche se l'app viene rimossa.", "Last file: {}": "Ultimo file: {}", "Saved. Keep the file outside this device too, for example in iCloud Drive.": "Salvato. Conservare il file anche fuori da questo dispositivo, per esempio in iCloud Drive.", "The copy kept on this device on {}": "La copia conservata su questo dispositivo del {}", "Latest price: {}{}": "Ultimo prezzo: {}{}", "This browser cannot run the app.": "Questo browser non può eseguire l'app.", "The app is already open in another tab. Close that one and reload.": "L'app è già aperta in un'altra scheda. Chiudere quella e ricaricare.", "The app could not start. Close it fully and open it again.": "L'app non è riuscita ad avviarsi. Chiuderla del tutto e riaprirla.", "The app stopped working. Everything entered before is still stored on this device.": "L'app ha smesso di funzionare. Tutto ciò che era stato inserito è ancora salvato su questo dispositivo.", "unknown error": "errore sconosciuto", "Taking over the portfolio of the earlier app…": "Recupero del portafoglio dall'app precedente…", "The portfolio of the earlier app is waiting. It is taken over once GitHub has made the price file: see the action Market data.": "Il portafoglio dell'app precedente è in attesa. Verrà recuperato quando GitHub avrà creato il file dei prezzi: vedere l'azione Market data.", "No portfolio": "Nessun portafoglio", "Show": "Mostra", "Everything": "Tutto", "{}, {} in {}": "{}, {} in {}", "Type": "Tipo", "Date": "Data", "Note": "Nota", "Save": "Salva", "Back": "Indietro", "Over {} month{}{}": "In {1} {2?mesi:mese}{3}", ", day {}": ", giorno {}", "From": "Dal", "Until": "Fino al", "Runs": "Esecuzioni", "{} and {}: {}": "{} e {}: {}", "Loading {}…": "Caricamento: {}…", "Index": "Indice", "Now {}": "Ora {}", "{}In {}": "{}In {}", "From {} on {} to {}{} on {}. {}{}": "Da {} il {} a {}{} il {}. {}{}", "From {} to {}": "Dal {} al {}", "This": "Questo", "Remove {}": "Togli {}", "Loading Python": "Caricamento di Python", "Loading the calculation libraries": "Caricamento delle librerie di calcolo", "Opening the program": "Apertura del programma", "Loading prices": "Caricamento dei prezzi", "Starting": "Avvio", "This is not a backup file of Portfolio Lab. Nothing was changed.": "Questo non è un file di backup di Portfolio Lab. Nulla è stato cambiato.", "This is not a Portfolio Lab backup.": "Questo non è un backup di Portfolio Lab.", "{} {}%": "{} {}%", "of {}": "di {}", "By {}": "Entro {}", "by {}": "entro {}", "{}% {}": "{}% {}", "{} to {}": "da {} a {}", "Follows": "Segue", "on {}": "il {}", "{} at {}": "{} a {}", "{} countries": "{} Paesi", "{} currencies": "{} valute", "{} of {}": "{} di {}", "inside": "dentro", "hold": "mantenere", "today": "oggi", "yesterday": "ieri", "with": "con", "back": "rientrati", "portfolio": "portafoglio", "portfolios": "portafogli", "holding": "titolo", "holdings": "titoli", "share": "azione", "price": "prezzo", "index": "indice", "currency": "valuta", "Remove": "Togli", "Demo with made-up trades": "Demo con operazioni inventate", "countries": "Paesi", "Follows investments": "Segue gli investimenti", "{} moved": "{} si è mosso del", "Work": "Lavoro", "Checking…": "Verifica…", "Opening…": "Apertura…", "Open the app": "Apri l'app", "{} point": "{} punto", "point": "punto", "since {}": "dal {}", "and {}": "e {}", "none": "nessuno", "{}, and {}": "{}, e {}", "{} and {} {}": "{} e {} {}", "local": "locali", "have": "hanno", "{} and {}, {}": "{} e {}, {}", "from": "da", "{} of": "{} di", "trade": "operazione", "trades": "operazioni", "Georgia": "Georgia", "Prices": "Prezzi", "Pull to update": "Trascinare per aggiornare", "Release to update": "Rilasciare per aggiornare", "Updating…": "Aggiornamento…", "No connection": "Nessuna connessione", "The prices could not be updated": "Aggiornamento dei prezzi non riuscito"};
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

/* ---------- the language, chosen here or in the app ---------- */
Lang.fill(FIRST_WORDS); Lang.watch();
{ const b = $('lang'), say = () => { b.textContent = Lang.now === 'it' ? 'English' : 'Italiano'; b.lang = Lang.now === 'it' ? 'en' : 'it'; }; say(); b.onclick = async () => { await Lang.set(Lang.now === 'it' ? 'en' : 'it'); say(); }; }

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
  d.innerHTML = `<p><b>${last ? 'New entries since the last backup file' : 'No backup file yet'}</b> ${last ? `of ${new Date(last.at).toLocaleDateString(Lang.dates(), {day: 'numeric', month: 'long'})}.` : ''} The portfolio is stored only on this device and is lost if the app is removed.</p><span><button class="btn primary" id="bk-save">Save a backup file</button> <button class="btn ghost" id="bk-later">Later</button></span>`;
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
const clock = d => d.toLocaleTimeString(Lang.dates(), {hour: '2-digit', minute: '2-digit'}), dayName = (d, long) => { const n = new Date(), y = new Date(n - DAY); return d.toDateString() === n.toDateString() ? 'today' : d.toDateString() === y.toDateString() ? 'yesterday' : d.toLocaleDateString(Lang.dates(), {day: 'numeric', month: 'short', ...(long && d.getFullYear() !== n.getFullYear() ? {year: 'numeric'} : {})}); };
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
const day = d => new Date(d + 'T12:00').toLocaleDateString(Lang.dates(), {day: 'numeric', month: 'long', year: 'numeric'});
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
    await replaceWith({bytes: b}, `${f.name}, file of ${new Date(f.lastModified).toLocaleDateString(Lang.dates(), {day: 'numeric', month: 'long', year: 'numeric'})}`); say('');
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
  if (last) q('#c-save').parentElement.insertAdjacentHTML('beforeend', ` <small>Last file: ${new Date(last.at).toLocaleDateString(Lang.dates(), {day: 'numeric', month: 'long', year: 'numeric'})}</small>`);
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
      window.plTime = asof => { const d = new Date(at * 1000); return d.toLocaleDateString('sv') === asof ? ` at ${d.toLocaleTimeString(Lang.dates(), {hour: '2-digit', minute: '2-digit'})}` : ''; };
      if (changed === 0) { const t = document.getElementById('price-time'); if (t) t.textContent = plTime(t.dataset.day); }
    }
    if (el && at) { const d = new Date(at * 1000), same = d.toDateString() === new Date().toDateString();
      el.textContent = `Latest price: ${same ? '' : d.toLocaleDateString(Lang.dates(), {day: 'numeric', month: 'short'}) + ', '}${d.toLocaleTimeString(Lang.dates(), {hour: '2-digit', minute: '2-digit'})}`; }
    if (changed) dispatchEvent(new Event('pl-live'));
  } catch {} finally { looking = false; }
}

// ---- pulling the page down from the upper half of the screen: the newest prices, and a look for a new version of the app
const PULL = 130;                                         // the way of the finger, in pixels, after which letting go updates
let pulling = false;
const pause = ms => new Promise(ok => setTimeout(ok, ms));
async function pullPrices() {
  const before = `${priceAt} ${await ask('asof')}`, get = async (u, o) => { const r = await fetch(u, o); if (!r.ok) throw new Error(u); return r.json(); };
  let st = await get('/api/refresh?force=false', {method: 'POST'});
  for (const end = Date.now() + 120000; st.running && Date.now() < end;) { await pause(700); st = await get('/api/status'); }
  while (looking) await pause(200);
  await live(); await status();
  dispatchEvent(new Event('pl-live'));
  return `${before === `${priceAt} ${await ask('asof')}` ? 'No newer prices' : 'Prices updated'} · ${$('st-p').textContent}`;
}
async function pullVersion() {
  await Promise.race([reg.update().catch(() => {}), pause(10000)]);
  const w = reg.installing;
  if (w) await Promise.race([new Promise(ok => { const look = () => w.state !== 'installing' && ok(); w.addEventListener('statechange', look); look(); }), pause(60000)]);
  if (reg.waiting) { laterUntil = 0; offerNew(); }
}
function pullDown() {
  const d = document.createElement('div'); d.id = 'pull'; d.setAttribute('role', 'status'); d.hidden = true;
  d.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 11a8 8 0 1 0-2.3 5.7M20 5v6h-6"/></svg><span></span>'; document.body.append(d);
  const say = t => { const s = d.lastChild; if (s.textContent !== t) s.textContent = t; }, at = y => d.style.transform = `translate(-50%, ${y}px)`;
  let from = null, way = 0, hideAt;
  const away = () => { d.classList.add('back'); at(-70); hideAt = setTimeout(() => d.hidden = true, 250); };
  // not over maps, charts and open windows, and not while something is being typed
  const fits = e => e.touches.length === 1 && !pulling && scrollY <= 0 && e.touches[0].clientY < innerHeight / 2
    && !document.querySelector('.modal, #show, dialog[open], .side.open') && !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName)
    && !e.target.closest('canvas, .chart, .map-wrap, .ev-tip, input, select, textarea');
  addEventListener('touchstart', e => { if (from && e.touches.length > 1) { from = null; if (way) away(); way = 0; return; } from = fits(e) ? [e.touches[0].clientX, e.touches[0].clientY] : null; way = 0; }, {passive: true});
  addEventListener('touchmove', e => {
    if (!from) return;
    const x = e.touches[0].clientX - from[0], y = e.touches[0].clientY - from[1];
    if (!way) { if (Math.abs(x) < 8 && Math.abs(y) < 8) return; if (y < Math.abs(x) * 1.5 || scrollY > 0 || !e.cancelable) { from = null; return; } clearTimeout(hideAt); d.hidden = false; d.classList.remove('back', 'busy'); }
    e.preventDefault();
    way = Math.max(1, y); at(Math.min(way, PULL * 1.4) * .5 - 50); d.firstChild.style.transform = `rotate(${Math.min(way / PULL, 1) * 270}deg)`;
    say(way >= PULL ? 'Release to update' : 'Pull to update');
  }, {passive: false});
  const end = async ok => {
    if (!from) return; from = null; const go = ok && way >= PULL; if (!way) return; way = 0;
    if (!go) return away();
    d.classList.add('back'); at(14); d.firstChild.style.transform = '';
    if (!navigator.onLine) say('No connection');
    else {
      pulling = window.plPull = true; d.classList.add('busy'); say('Updating…');
      const [prices] = await Promise.all([pullPrices().catch(e => { console.error(e); return 'The prices could not be updated'; }), pullVersion().catch(console.error)]);
      d.classList.remove('busy'); say(prices); pulling = window.plPull = false;
    }
    hideAt = setTimeout(away, 3500);
  };
  addEventListener('touchend', () => end(true)); addEventListener('touchcancel', () => end(false));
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
    Lang.ready = true; await Lang.load().catch(console.error);
    document.open(); Lang.watch(); document.write(s.html); document.close(); Lang.watch();
    const ready = () => { const b = document.getElementById('btn-copy'); if (!b) return setTimeout(ready, 100); b.onclick = () => backupPanel(); if (note) backupPanel(note); else if (s.empty) welcome(); demoNote(); watchNew(); pullDown(); status(); setInterval(status, 60000); ['online', 'offline', 'pl-live', 'hashchange'].forEach(x => addEventListener(x, () => setTimeout(status, 300))); ready1.then(live); setInterval(live, 60000); ready1.then(remind); setInterval(remind, 60000); addEventListener('hashchange', () => setTimeout(remind, 1500)); document.addEventListener('visibilitychange', live); }; ready();
  } catch (e) { console.error(e); fail(plainly(e), e.message || String(e)); }
})();
