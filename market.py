"""Run by GitHub on a schedule: collects closing prices, company and fund background, inflation, rates and headlines in market.json."""
import csv, datetime as dt, email.utils, io, json, math, os, re, sys, time, urllib.request
import xml.etree.ElementTree as ET

NOW = dt.datetime.now(dt.timezone.utc)
DAILY, LONG = '2018-01-01', '2006-01-01'
# Besides tickers.txt: indices, funds that stand in for young ones in past crises, large companies, national share indices
FUNDS = 'XGLE.DE SPY EFA EEM VGK QQQ SMH XLV XLE XLU XLK XLF XLI XLY XLP XLB XLRE XLC ITA'.split()
COMPANIES = 'AAPL NVDA MSFT GOOG AMZN AVGO META LLY TSLA BRK-B JPM MU AMD WMT PLTR INTC CSCO TSM SMSN.L V BAC'.split()
COUNTRIES = '^GSPC 000300.SS ^TWII ^KS11 ^N225 ^HSI ^NSEI ^GDAXI ^FCHI FTSEMIB.MI ^AEX ^IBEX ^FTSE ^SSMI ^GSPTSE ^AXJO ^STOXX'.split()
LAB_INDICES = '^NDX BTC-USD'.split()
SECTORS = 'technology financial-services healthcare consumer-cyclical communication-services industrials consumer-defensive energy basic-materials real-estate utilities'.split()
FEEDS = [('ECB', 'https://www.ecb.europa.eu/rss/press.html'), ('Federal Reserve', 'https://www.federalreserve.gov/feeds/press_all.xml'),
         ('BBC Business', 'https://feeds.bbci.co.uk/news/business/rss.xml'), ('BBC World', 'https://feeds.bbci.co.uk/news/world/rss.xml')]
FRED = 'https://fred.stlouisfed.org/graph/fredgraph.csv?id='
FRED_SERIES = ['CP0000EZ19M086NEST', 'CPIAUCSL', 'INDIRLTLT01STM'] + [f'IRLTLT01{c}M156N' for c in 'US GB JP CH CA AU KR NO MX IL ZA NZ CL DE IT FR ES'.split()]
OECD = 'https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_FINMARK,/.M.IRLT+IRSTCI.PA.....?startPeriod=2006-01&format=csv'
INFO = ('quoteType longName shortName currency currentPrice regularMarketPrice previousClose dividendRate trailingAnnualDividendRate longBusinessSummary sector industry country website '
        'fiftyTwoWeekLow fiftyTwoWeekHigh totalAssets category fundFamily netExpenseRatio fullTimeEmployees marketCap trailingPE forwardPE priceToBook profitMargins revenueGrowth '
        'returnOnEquity beta financialCurrency targetMeanPrice targetLowPrice targetHighPrice numberOfAnalystOpinions recommendationKey').split()


def get(url, timeout=60):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (portfolio-lab)'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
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
    return now.hour >= (17 if re.search(r'\.(DE|MI|PA|AS|L|SW)$', ticker) else 21)


def num(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def short(x):
    return float(f'{x:.7g}')


def closes(ticker, now=NOW):
    import yfinance as yf
    for attempt in range(3):
        try:
            t = yf.Ticker(ticker)
            h = t.history(start=LONG, auto_adjust=False, actions=True)
            days = [d.date().isoformat() for d in h.index]
            adj = h['Adj Close'] if 'Adj Close' in h else h['Close']
            rows = {d: (short(c), short(a if a == a else c)) for d, c, a in zip(days, h['Close'], adj) if c == c and c > 0 and complete(d, ticker, now)}
            if not rows:
                raise ValueError('no prices')
            events = {k: [[d, float(v)] for d, v in zip(days, h[c]) if v == v and v and d >= DAILY and d in rows] if c in h else [] for k, c in (('div', 'Dividends'), ('split', 'Stock Splits'))}
            md = t.history_metadata or {}
            weekly = {}
            for d in sorted(x for x in rows if x < DAILY):           # last close of each week
                weekly[dt.date.fromisoformat(d).isocalendar()[:2]] = (d, rows[d][1])
            return {'rows': {d: v for d, v in rows.items() if d >= DAILY}, 'currency': md.get('currency') or '', 'full': md.get('longName') or md.get('shortName') or '',
                    'type': md.get('instrumentType') or '', **events, 'long': {'d': [w[0] for w in weekly.values()], 'c': [w[1] for w in weekly.values()]}}
        except Exception as e:
            print(ticker, 'attempt', attempt + 1, str(e)[:200])
        time.sleep(4 * (attempt + 1))
    return None


def background(ticker):
    """What company and fund pages show. Every part may fail on its own."""
    import yfinance as yf
    t, out = yf.Ticker(ticker), {}

    def part(name, fn):
        try:
            v = fn()
            if v:
                out[name] = v
        except Exception as e:
            print(ticker, name, str(e)[:120])
    part('info', lambda: {k: v for k, v in (t.info or {}).items() if k in INFO and isinstance(v, (str, int, float)) and v == v})
    kind = out.get('info', {}).get('quoteType')
    part('news', lambda: (t.news or [])[:8])
    if kind == 'EQUITY':
        part('calendar', lambda: {k: [str(x) for x in v] if isinstance(v, (list, tuple)) else str(v) for k, v in (t.calendar or {}).items() if 'Date' in k})

        def results():
            df = t.income_stmt
            names = [n for n in ('Total Revenue', 'Operating Revenue', 'Net Income', 'Net Income Common Stockholders') if n in df.index]
            return {'cols': [str(c)[:10] for c in df.columns], 'names': names, 'rows': [[num(x) for x in df.loc[n]] for n in names]} if names else None
        part('results', results)
    if kind == 'ETF':
        def fund():
            f = t.funds_data
            top = f.top_holdings
            return {'sectors': {k: num(v) for k, v in (f.sector_weightings or {}).items()},
                    'top': [[str(s), str(r.get('Name') or s), num(r.get('Holding Percent'))] for s, r in top.iterrows()] if top is not None else []}
        part('fund', fund)
    return out


def sector(key):
    import yfinance as yf
    s = yf.Sector(key)
    table = lambda df: [[str(i), str(r.get('name') or i), num(r.get('market weight'))] for i, r in df.head(12).iterrows()]
    return {'overview': {k: v for k, v in (s.overview or {}).items() if isinstance(v, (str, int, float))}, 'top': table(s.top_companies), 'industries': table(s.industries)}


def inflation(raw):
    rows = [r for r in csv.reader(io.StringIO(raw)) if len(r) == 2 and re.match(r'\d{4}-', r[0]) and r[1] not in ('', '.')]
    return {'source': 'Eurostat HICP, through FRED', 'points': [[d, float(v)] for d, v in rows][-108:]}


def slim_oecd(raw):
    keep = ['REF_AREA', 'MEASURE', 'TIME_PERIOD', 'OBS_VALUE']
    out = io.StringIO()
    w = csv.DictWriter(out, keep, extrasaction='ignore')
    w.writeheader()
    w.writerows(csv.DictReader(io.StringIO(raw)))
    return out.getvalue()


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
    dates, out = sorted({d for s in series.values() for d in s['rows']}), {}
    for t, s in series.items():
        c, a = [s['rows'].get(d, (None, None))[0] for d in dates], [s['rows'].get(d, (None, None))[1] for d in dates]
        out[t] = {k: s[k] for k in ('name', 'full', 'type', 'group', 'currency', 'div', 'split')} | {'c': c}
        if any(x and abs(x / y - 1) > 1e-5 for x, y in zip(a, c)):
            out[t]['a'] = a
    return dates, out


def main():
    try:
        old = json.loads(get(f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/data/market.json"))
    except Exception:
        old = {}
    lab_old = old.get('lab') or {}
    mine = tickers(open('tickers.txt', encoding='utf-8').read())
    listed = {t for t, _, _ in mine}
    extra = [(t, t, 'extra') for t in dict.fromkeys(LAB_INDICES + FUNDS + COMPANIES + COUNTRIES) if t not in listed]
    series, failed = {}, []
    for t, name, group in mine + extra:
        s = closes(t)
        if s is None:
            failed.append(t)
            k = old.get('series', {}).get(t)
            if not k or 'div' not in k:
                continue
            s = {**k, 'rows': {d: (c, a) for d, c, a in zip(old['dates'], k['c'], k.get('a') or k['c']) if c}, 'long': lab_old.get('long', {}).get(t) or {'d': [], 'c': []}}
        series[t] = {**s, 'name': name if group != 'extra' else s.get('full') or t, 'group': group}
        time.sleep(.5)
    if not series:
        sys.exit('No prices were loaded. The last file stays.')
    dates, packed = pack(series)
    lab = {'long': {t: s['long'] for t, s in series.items() if s['long']['d']}, 'info': {}, 'sectors': {}, 'web': {}}
    for t in dict.fromkeys([t for t, _, g in mine if g in ('holding', 'index')] + COMPANIES):
        lab['info'][t] = {**(lab_old.get('info', {}).get(t) or {}), **background(t)}
        time.sleep(.5)
    for k in SECTORS:
        try:
            lab['sectors'][k] = sector(k)
        except Exception as e:
            print('sector', k, str(e)[:120])
            if k in lab_old.get('sectors', {}):
                lab['sectors'][k] = lab_old['sectors'][k]
    for name, url, tidy in [(f'fred.stlouisfed.org?{s}', FRED + s, str) for s in FRED_SERIES] + [('sdmx.oecd.org', OECD, slim_oecd), ('api.dawum.de', 'https://api.dawum.de/', str),
                            ('api.votehub.com', 'https://api.votehub.com/polls?poll_type=approval&subject=donald-trump', str)]:
        try:
            lab['web'][name] = tidy(get(url, 90).decode())
        except Exception as e:
            print(name, str(e)[:120])
            if name in lab_old.get('web', {}):
                lab['web'][name] = lab_old['web'][name]
    out = {'updated': NOW.isoformat(timespec='minutes'), 'source': 'Yahoo Finance, daily closes', 'dates': dates, 'series': packed, 'failed': [t for t in failed if t in listed], 'lab': lab}
    try:
        out['inflation'] = inflation(lab['web']['fred.stlouisfed.org?CP0000EZ19M086NEST'])
    except Exception:
        out['inflation'] = old.get('inflation')
    out['news'] = []
    for source, url in FEEDS:
        try:
            out['news'] += headlines(source, get(url))
        except Exception as e:
            print(source, e)
    json.dump(out, open('market.json', 'w', encoding='utf-8'), separators=(',', ':'), ensure_ascii=False, default=str)
    print(len(series), 'series,', len(dates), 'days,', os.path.getsize('market.json') // 1000, 'kB, failed:', failed)


if __name__ == '__main__':
    main()
