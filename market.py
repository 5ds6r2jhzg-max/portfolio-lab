"""Fetches daily closes, euro-area inflation and headlines into market.json. Run by GitHub once or twice a day."""
import csv, datetime as dt, email.utils, io, json, os, re, sys, time, urllib.request
import xml.etree.ElementTree as ET

NOW = dt.datetime.now(dt.timezone.utc)
FEEDS = [('ECB', 'https://www.ecb.europa.eu/rss/press.html'), ('Federal Reserve', 'https://www.federalreserve.gov/feeds/press_all.xml'),
         ('BBC Business', 'https://feeds.bbci.co.uk/news/business/rss.xml'), ('BBC World', 'https://feeds.bbci.co.uk/news/world/rss.xml')]
INFLATION = 'https://fred.stlouisfed.org/graph/fredgraph.csv?id=CP0000EZ19M086NEST'

def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (portfolio-lab)'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()

def tickers(text):
    out = []
    for line in text.splitlines():
        p = [x.strip() for x in line.split('#')[0].split('|')]
        if p[0]:
            out.append((p[0], p[1] if len(p) > 1 else p[0], p[2] if len(p) > 2 else 'holding'))
    return out

def complete(day, ticker, now):
    """A bar of today counts only once its market has closed."""
    if day < now.date().isoformat():
        return True
    return now.hour >= (17 if re.search(r'\.(DE|MI|PA|AS)$', ticker) else 21)

def closes(ticker):
    import yfinance as yf
    for attempt in range(3):
        try:
            t = yf.Ticker(ticker)
            h = t.history(start=(NOW - dt.timedelta(days=5 * 366)).date().isoformat(), auto_adjust=False)
            rows = {i.date().isoformat(): round(float(c), 4) for i, c in h['Close'].items() if c == c and c > 0}
            rows = {d: c for d, c in rows.items() if complete(d, ticker, NOW)}
            if rows:
                return rows, (t.history_metadata or {}).get('currency') or ''
        except Exception as e:
            print(ticker, 'attempt', attempt + 1, e)
        time.sleep(5 * (attempt + 1))
    return None, None

def inflation(raw):
    rows = [r for r in csv.reader(io.StringIO(raw)) if len(r) == 2 and re.match(r'\d{4}-', r[0]) and r[1] not in ('', '.')]
    return {'source': 'Eurostat HICP, through FRED', 'points': [[d, float(v)] for d, v in rows][-72:]}

def headlines(source, raw, n=5):
    out = []
    for i in ET.fromstring(raw).iter('item'):
        link, title = (i.findtext('link') or '').strip(), (i.findtext('title') or '').strip()
        if not title or not link.startswith('https://'):
            continue
        try:
            day = email.utils.parsedate_to_datetime(i.findtext('pubDate')).date().isoformat()
        except Exception:
            day = ''
        out.append({'source': source, 'title': title[:200], 'url': link, 'date': day})
    return sorted(out, key=lambda x: x['date'], reverse=True)[:n]

def pack(series):
    dates = sorted({d for s in series.values() for d in s['rows']})
    return dates, {t: {'name': s['name'], 'group': s['group'], 'currency': s['currency'], 'c': [s['rows'].get(d) for d in dates]} for t, s in series.items()}

def main():
    try:
        old = json.loads(get(f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/data/market.json"))
    except Exception:
        old = {}
    series, failed = {}, []
    for t, name, group in tickers(open('tickers.txt', encoding='utf-8').read()):
        rows, currency = closes(t)
        if rows is None:
            failed.append(t)
            kept = old.get('series', {}).get(t)
            if not kept:
                continue
            rows, currency = {d: c for d, c in zip(old['dates'], kept['c']) if c}, kept['currency']
        series[t] = {'name': name, 'group': group, 'currency': currency, 'rows': rows}
        time.sleep(1)
    if not series:
        sys.exit('No prices were loaded. The last file stays.')
    dates, packed = pack(series)
    out = {'updated': NOW.isoformat(timespec='minutes'), 'source': 'Yahoo Finance, daily closes', 'dates': dates, 'series': packed, 'failed': failed}
    try:
        out['inflation'] = inflation(get(INFLATION).decode())
    except Exception as e:
        print('inflation', e); out['inflation'] = old.get('inflation')
    out['news'] = []
    for source, url in FEEDS:
        try:
            out['news'] += headlines(source, get(url))
        except Exception as e:
            print(source, e)
    json.dump(out, open('market.json', 'w', encoding='utf-8'), separators=(',', ':'), ensure_ascii=False)
    print(len(series), 'series,', len(dates), 'days, failed:', failed)

if __name__ == '__main__':
    main()
