"""Run by GitHub on a schedule: collects closing prices, company and fund background, inflation, rates and headlines in market.json."""
import builtins, csv, datetime as dt, email.utils, functools, io, json, math, os, re, sys, threading, time, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

NOW = dt.datetime.now(dt.timezone.utc)
START = time.monotonic()
PRICES_UNTIL, BACKGROUND_UNTIL, WEB_UNTIL = 7 * 60, 10 * 60, 13 * 60      # seconds since the start; GitHub stops the job after 20 minutes
print = functools.partial(builtins.print, flush=True)


class Busy(Exception):
    """The source asked for fewer requests."""


def left(until):
    return until - (time.monotonic() - START)


def within(seconds, fn, *a):
    """The result of fn, or an error when it takes too long. A hanging download can't hold up the rest."""
    box = {}

    def run():
        try:
            box['v'] = fn(*a)
        except BaseException as e:
            box['e'] = e
    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(seconds)
    if t.is_alive():
        raise TimeoutError(f'no answer within {seconds} seconds')
    if 'e' in box:
        raise box['e']
    return box['v']

DAILY, LONG = '2018-01-01', '2006-01-01'
# Besides tickers.txt: indices, funds that stand in for young ones in past crises, large companies, national share indices
FUNDS = 'XGLE.DE SPY EFA EEM VGK QQQ SMH XLV XLE XLU XLK XLF XLI XLY XLP XLB XLRE XLC ITA'.split()
COMPANIES = 'AAPL NVDA MSFT GOOG AMZN AVGO META LLY TSLA BRK-B JPM MU AMD WMT PLTR INTC CSCO TSM SMSN.L V BAC'.split()
BOND_FUNDS = 'SHY IEF TLT IS0L.DE IGLT.L BWX EMB EUN5.DE EUNW.DE LQD HYG SLXX.L CEMB'.split()
# Single bonds of the page Fixed income: ISIN and market (MOTX: MOT, ETLX: EuroTLX)
BONDS = '''DE000BU25075-MOTX DE000BU27022-MOTX DE000BU2Z072-MOTX DE000BU2T000-MOTX DE000BU2D012-MOTX FR0014018OI0-MOTX FR0014018YR0-MOTX FR0014016CV2-MOTX IT0005671273-MOTX
IT0005648149-MOTX IT0005668238-MOTX ES00000120N0-MOTX NL0000102234-MOTX GR0114033583-MOTX XS3268043554-MOTX XS3269555234-MOTX XS2330503694-MOTX XS2330514899-MOTX US912810FJ26-ETLX
US912810FM54-ETLX US912810PT97-ETLX US912810UG12-ETLX US900123DA57-ETLX US900123DD96-ETLX US037833BH21-ETLX US037833DD98-ETLX US023135AP19-ETLX XS2937307929-ETLX XS2937308067-ETLX
XS2739132897-ETLX IT0005521171-MOTX XS2581393134-ETLX XS0161100515-ETLX XS2438616240-ETLX XS0306646042-ETLX'''.split()
BONDS_UNTIL = 12 * 60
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


def from_chart(ticker):
    """One request to Yahoo's chart data: [(day, close, adjusted close)], dividends, splits, facts."""
    q = urllib.parse.urlencode({'period1': int(dt.datetime.fromisoformat(LONG + 'T00:00:00+00:00').timestamp()), 'period2': int(time.time()), 'interval': '1d', 'events': 'div,splits'})
    try:
        d = json.loads(get(f'https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(ticker)}?{q}', 15))['chart']['result'][0]
    except urllib.error.HTTPError as e:
        raise (Busy('Yahoo: too many requests') if e.code == 429 else e)
    m, day = d['meta'], lambda t: dt.datetime.fromtimestamp(t + d['meta'].get('gmtoffset', 0), dt.timezone.utc).date().isoformat()
    close = d['indicators']['quote'][0]['close']
    adj = (d['indicators'].get('adjclose') or [{}])[0].get('adjclose') or close
    ev = d.get('events') or {}
    return ([(day(t), c, a) for t, c, a in zip(d['timestamp'], close, adj)], [(day(x['date']), x['amount']) for x in (ev.get('dividends') or {}).values()],
            [(day(x['date']), x['numerator'] / x['denominator']) for x in (ev.get('splits') or {}).values() if x.get('denominator')],
            {'currency': m.get('currency'), 'longName': m.get('longName') or m.get('shortName'), 'instrumentType': m.get('instrumentType')})


def from_library(ticker):
    import yfinance as yf
    t = yf.Ticker(ticker)
    h = t.history(start=LONG, auto_adjust=False, actions=True)
    days = [d.date().isoformat() for d in h.index]
    ev = lambda c: [(d, float(v)) for d, v in zip(days, h[c]) if v == v and v] if c in h else []
    return list(zip(days, h['Close'], h['Adj Close'] if 'Adj Close' in h else h['Close'])), ev('Dividends'), ev('Stock Splits'), t.history_metadata or {}


def closes(ticker, now=NOW):
    busy = False
    for source in (from_chart, from_library):
        try:
            raw, div, split, md = within(25, source, ticker)
            rows = {d: (short(c), short(a if a and a == a else c)) for d, c, a in raw if c and c == c and complete(d, ticker, now)}
            if not rows:
                raise ValueError('no prices')
            weekly = {}
            for d in sorted(x for x in rows if x < DAILY):           # last close of each week
                weekly[dt.date.fromisoformat(d).isocalendar()[:2]] = (d, rows[d][1])
            keep = lambda l: sorted([d, float(v)] for d, v in l if d >= DAILY and d in rows)
            return {'rows': {d: v for d, v in rows.items() if d >= DAILY}, 'currency': md.get('currency') or '', 'full': md.get('longName') or md.get('shortName') or '',
                    'type': md.get('instrumentType') or '', 'div': keep(div), 'split': keep(split), 'long': {'d': [w[0] for w in weekly.values()], 'c': [w[1] for w in weekly.values()]}}
        except Exception as e:
            busy = busy or isinstance(e, Busy) or 'Too Many' in str(e) or 'RateLimit' in type(e).__name__
            print(' ', ticker, source.__name__, type(e).__name__, str(e)[:160])
    if busy:
        raise Busy(ticker)
    return None


def quote(ticker):
    m = json.loads(within(20, get, f'https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(ticker)}?range=1d&interval=1d', 15))['chart']['result'][0]['meta']
    when = m['regularMarketTime']
    return {'p': float(m['regularMarketPrice']), 't': when, 'd': dt.datetime.fromtimestamp(when + m.get('gmtoffset', 0), dt.timezone.utc).date().isoformat(), 'c': m.get('currency') or ''}


OTHER_EXCHANGES = ('SG', 'MU', 'F')      # Stuttgart, Munich, Frankfurt floor: the same shares and funds, traded longer than on Xetra


def live():
    """The latest price of each line in tickers.txt, for the dashboard during the day. Where Xetra is closed, the newest
    price of the same security on another German exchange counts, if it is close to the one on Xetra."""
    out, busy = {}, 0

    def ask(t):
        nonlocal busy
        try:
            return quote(t)
        except Exception as e:
            print(t, type(e).__name__, str(e)[:120])
            busy += '429' in str(e)
        finally:
            time.sleep(.2)
    listed = tickers(open('tickers.txt', encoding='utf-8').read())
    for t, _, _ in listed:
        if busy < 3:
            x = ask(t)
            if x:
                out[t] = x
    for t in [t for t in out if t.endswith('.DE') and time.time() - out[t]['t'] > 2700]:
        main = out[t]
        for place in OTHER_EXCHANGES:
            if busy >= 3 or left(5 * 60) < 0:
                break
            x = ask(f'{t[:-3]}.{place}')
            if x and x['c'] == main['c'] and x['t'] > out[t]['t'] and .9 < x['p'] / main['p'] < 1.1:
                out[t] = {**x, 'at': place}
        print(t, main['p'], main['d'], '->', out[t]['p'], out[t]['d'], out[t].get('at', 'Xetra'))
    print(len(out), 'prices')
    if not out:
        sys.exit('No prices were loaded.')
    json.dump({'updated': NOW.isoformat(timespec='minutes'), 'prices': out}, open('live.json', 'w'), separators=(',', ':'))


def as_csv(months):
    return 'observation_date,VALUE\n' + '\n'.join(f'{m}-01,{v}' for m, v in sorted(months.items()))


def eurostat(geo):
    """Euro-area consumer prices by month, from the newest base year that Eurostat offers."""
    j = json.loads(within(60, get, f'https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/prc_hicp_minr?format=JSON&lang=EN&geo={geo}&coicop18=TOTAL&sinceTimePeriod=2010-01', 40))
    cats, best = {d: j['dimension'][d]['category']['index'] for d in j['id']}, {}
    for unit in sorted((u for u in cats['unit'] if u.startswith('I')), reverse=True):
        got = {}
        for month, at in cats['time'].items():
            i = 0
            for d, size in zip(j['id'], j['size']):
                i = i * size + (at if d == 'time' else cats[d][unit] if d == 'unit' else 0)
            if j['value'].get(str(i)) is not None:
                got[month[:7]] = float(j['value'][str(i)])
        if len(got) > len(best):
            best = got
    return best


def ecb(key):
    rows = csv.DictReader(io.StringIO(within(60, get, f'https://data-api.ecb.europa.eu/service/data/{key}?format=csvdata&startPeriod=2010-01', 40).decode()))
    return {r['TIME_PERIOD'][:7]: float(r['OBS_VALUE']) for r in rows if r['OBS_VALUE']}


def bls():
    """American consumer prices from the Bureau of Labor Statistics, seasonally adjusted."""
    body = json.dumps({'seriesid': ['CUSR0000SA0'], 'startyear': str(NOW.year - 9), 'endyear': str(NOW.year)}).encode()
    req = urllib.request.Request('https://api.bls.gov/publicAPI/v1/timeseries/data/', data=body, headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=30) as r:
        j = json.loads(r.read())
    return {f"{x['year']}-{x['period'][1:]}": num(x['value']) for x in j['Results']['series'][0]['data'] if x['period'] <= 'M12' and num(x['value'])}


def consumer_prices(web):
    """Newest euro-area and American series. Kept in the shape of FRED's files, which the app reads."""
    for key, sources in (('CP0000EZ19M086NEST', [lambda: eurostat('EA'), lambda: ecb('HICP/M.U2.N.000000.4D0.INX'), lambda: ecb('ICP/M.U2.N.000000.4.INX')]), ('CPIAUCSL', [lambda: within(40, bls)])):
        have = web.get(f'fred.stlouisfed.org?{key}', '')
        best = {r[0][:7]: float(r[1]) for r in csv.reader(io.StringIO(have)) if len(r) == 2 and num(r[1])}
        for n, source in enumerate(sources):
            try:
                got = source()
                if len(got) > 24 and max(got) >= max(best or ['']):
                    best = got
                    print(key, 'source', n + 1, 'latest month', max(got))
                    break
            except Exception as e:
                print(key, 'source', n + 1, type(e).__name__, str(e)[:120])
        if best:
            web[f'fred.stlouisfed.org?{key}'] = as_csv(best)


def background(ticker):
    """What company and fund pages show. Every part may fail on its own."""
    import yfinance as yf
    t, out = yf.Ticker(ticker), {}

    def part(name, fn):
        try:
            v = within(20, fn)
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
    if ticker in BOND_FUNDS or ticker == 'XGLE.DE':
        def bond():
            f = t.funds_data
            h, r = f.bond_holdings, f.bond_ratings
            got = {str(i): num(x.iloc[0]) for i, x in h.iterrows()} if h is not None else {}
            return {'duration': got.get('Duration'), 'maturity': got.get('Maturity'), 'ratings': {k: num(v) for k, v in (r or {}).items() if num(v)}}
        part('bond', bond)
    return out


def bond_history(sym):
    """Closing prices of one bond over two years, from the download on its Euronext page; else the latest one on Borsa Italiana's page."""
    isin, mic = sym.split('-')
    end = NOW.date()
    q = urllib.parse.urlencode({'format': 'csv', 'decimal_separator': '.', 'date_form': 'd/m/Y', 'op': '', 'adjusted': 'Y', 'base100': '', 'startdate': (end - dt.timedelta(days=730)).isoformat(), 'enddate': end.isoformat()})
    try:
        req = urllib.request.Request(f'https://live.euronext.com/en/ajax/AwlHistoricalPrice/getFullDownloadAjax/{sym}?{q}', headers={'User-Agent': 'Mozilla/5.0 (portfolio-lab)', 'Referer': f'https://live.euronext.com/en/product/bonds/{sym}'})
        with urllib.request.urlopen(req, timeout=20) as r:
            lines = r.read().decode('utf-8-sig').splitlines()
        head = next(i for i, x in enumerate(lines) if x.strip('"').startswith('Date'))
        names, rows = [c.strip('"') for c in lines[head].split(';')], {}
        k = names.index('Close')
        for x in lines[head + 1:]:
            c = [y.strip('"') for y in x.split(';')]
            if len(c) > k and num(c[k]):
                rows[dt.datetime.strptime(c[0], '%d/%m/%Y').date().isoformat()] = num(c[k])
        if rows:
            return {'d': sorted(rows), 'c': [rows[d] for d in sorted(rows)], 'src': 'Euronext'}
    except Exception as e:
        print(' ', sym, 'euronext', type(e).__name__, str(e)[:100])
    path = 'eurotlx' if mic == 'ETLX' else 'mot/btp' if isin.startswith('IT000') and isin != 'IT0005521171' else 'mot/euro-obbligazioni'
    text = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', get(f'https://www.borsaitaliana.it/borsa/obbligazioni/{path}/scheda/{sym}.html?lang=en', 20).decode('utf-8', 'replace')))
    m = re.search(r'Reference price\s+([\d.,]+)\s+Reference price date\s+(\d{2})/(\d{2})/(\d{4})', text)
    if not m:
        raise ValueError('no reference price')
    return {'d': [f'{m[4]}-{m[3]}-{m[2]}'], 'c': [float(m[1].replace(',', ''))], 'src': 'Borsa Italiana'}


def bond_prices(old):
    """ISIN -> closing prices. What a source does not give any more is kept from the last file."""
    out, misses = dict(old), 0
    for sym in sorted(BONDS, key=lambda s: s.split('-')[0] in old):
        if left(BONDS_UNTIL) < 0 or misses >= 6:
            break
        isin = sym.split('-')[0]
        try:
            new = within(45, bond_history, sym)
            misses = 0
        except Exception as e:
            misses += 1
            print(' ', sym, str(e)[:100])
            continue
        had = out.get(isin) or {'d': [], 'c': []}
        both = {**dict(zip(had['d'], had['c'])), **dict(zip(new['d'], new['c']))}
        days = sorted(both)[-560:]
        out[isin] = {'d': days, 'c': [both[d] for d in days], 'src': new['src']}
        time.sleep(.5)
    print(f'bonds after {time.monotonic() - START:.0f} seconds: {len(out)} of {len(BONDS)}, last {max([x["d"][-1] for x in out.values()] or ["never"])}')
    return out


def stability():
    """Political stability by country, World Bank (Worldwide Governance Indicators)."""
    for code, more in (('GOV_WGI_PV.EST', ''), ('PV.EST', '&source=3'), ('PV.EST', '')):
        try:
            j = json.loads(within(40, get, f'https://api.worldbank.org/v2/country/all/indicator/{code}?format=json&mrnev=1&per_page=400{more}', 30))
            v = {x['countryiso3code']: [round(float(x['value']), 2), x['date']] for x in j[1] or [] if x.get('value') is not None and x.get('countryiso3code')}
            if v:
                return v
        except Exception as e:
            print('stability', code, str(e)[:100])
    return None


def sector(key):
    import yfinance as yf
    s = yf.Sector(key)
    table = lambda df: [[str(i), str(r.get('name') or i), num(r.get('market weight'))] for i, r in df.head(12).iterrows()]
    return {'overview': {k: v for k, v in (s.overview or {}).items() if isinstance(v, (str, int, float))}, 'top': table(s.top_companies), 'industries': table(s.industries)}


def inflation(raw):
    rows = [r for r in csv.reader(io.StringIO(raw)) if len(r) == 2 and re.match(r'\d{4}-', r[0]) and r[1] not in ('', '.')]
    return {'source': 'Eurostat, consumer prices of the euro area', 'points': [[d, float(v)] for d, v in rows][-108:]}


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
    extra = [(t, t, 'extra') for t in dict.fromkeys(LAB_INDICES + FUNDS + BOND_FUNDS + COMPANIES + COUNTRIES) if t not in listed]
    known = {t for t, x in old.get('series', {}).items() if 'div' in x}
    extra.sort(key=lambda x: x[0] in known)               # what was never loaded comes first, so gaps close run by run
    series, failed, pauses = {}, [], 0
    for t, name, group in mine + extra:
        s = None
        if left(PRICES_UNTIL) > 0 and pauses < 3:
            try:
                s = closes(t)
            except Busy:
                pauses += 1
                if pauses < 3:
                    print(f'  asked to slow down, waiting {45 * pauses} seconds')
                    time.sleep(45 * pauses)
                    try:
                        s = closes(t)
                    except Busy:
                        pass
        if s is None:
            failed.append(t)
            if t not in known:
                continue
            k = old['series'][t]
            s = {**k, 'rows': {d: (c, a) for d, c, a in zip(old['dates'], k['c'], k.get('a') or k['c']) if c}, 'long': lab_old.get('long', {}).get(t) or {'d': [], 'c': []}}
        else:
            print(t, len(s['rows']), 'days, last', max(s['rows']))
            time.sleep(.3)
        series[t] = {**s, 'name': name if group != 'extra' else s.get('full') or t, 'group': group}
    print(f'prices after {time.monotonic() - START:.0f} seconds: {len(series)} loaded, {len(failed)} not')
    if not any(t in series for t in listed):
        sys.exit('No prices were loaded. The last file stays. The lines above say why.')
    dates, packed = pack(series)
    lab = {'long': {t: s['long'] for t, s in series.items() if s['long']['d']}, 'info': {}, 'sectors': {}, 'web': {}}
    lab['info'], lab['sectors'] = dict(lab_old.get('info') or {}), dict(lab_old.get('sectors') or {})
    todo = dict.fromkeys([t for t, _, g in mine if g in ('holding', 'index')] + COMPANIES + BOND_FUNDS + ['XGLE.DE'])
    misses = 0
    for t in sorted(todo, key=lambda t: t in lab['info']):
        if left(BACKGROUND_UNTIL) < 0 or misses >= 4:
            break
        got = background(t)
        misses = 0 if got.get('info') else misses + 1
        if got:
            lab['info'][t] = {**lab['info'].get(t, {}), **got}
    for k in sorted(SECTORS, key=lambda k: k in lab['sectors']):
        if left(BACKGROUND_UNTIL) < 0 or misses >= 4:
            break
        try:
            lab['sectors'][k] = within(20, sector, k)
        except Exception as e:
            print('sector', k, str(e)[:120])
    print(f'background after {time.monotonic() - START:.0f} seconds: {len(lab["info"])} instruments, {len(lab["sectors"])} sectors')
    web = [(f'fred.stlouisfed.org?{s}', FRED + s, str) for s in FRED_SERIES] + [('sdmx.oecd.org', OECD, slim_oecd), ('api.dawum.de', 'https://api.dawum.de/', str),
                                                                             ('api.votehub.com', 'https://api.votehub.com/polls?poll_type=approval&subject=donald-trump', str)]
    lab['web'] = dict(lab_old.get('web') or {})
    for name, url, tidy in web:
        if left(WEB_UNTIL) < 0:
            break
        try:
            lab['web'][name] = tidy(within(40, get, url, 30).decode())
        except Exception as e:
            print(name, str(e)[:120])
    consumer_prices(lab['web'])
    lab['bonds'], lab['stability'] = bond_prices(lab_old.get('bonds') or {}), stability() or lab_old.get('stability') or {}
    out = {'updated': NOW.isoformat(timespec='minutes'), 'source': 'Yahoo Finance, daily closes', 'dates': dates, 'series': packed, 'failed': [t for t in failed if t in listed], 'lab': lab}
    try:
        out['inflation'] = inflation(lab['web']['fred.stlouisfed.org?CP0000EZ19M086NEST'])
    except Exception:
        out['inflation'] = old.get('inflation')
    out['news'] = []
    for source, url in FEEDS:
        try:
            out['news'] += headlines(source, within(20, get, url, 15))
        except Exception as e:
            print(source, e)
    json.dump(out, open('market.json', 'w', encoding='utf-8'), separators=(',', ':'), ensure_ascii=False, default=str)
    print(len(series), 'series,', len(dates), 'days,', os.path.getsize('market.json') // 1000, 'kB, failed:', failed)


if __name__ == '__main__':
    code = 0
    try:
        live() if sys.argv[1:] == ['live'] else main()
    except SystemExit as e:
        print(e)
        code = 1
    sys.stdout.flush()
    os._exit(code)                                         # downloads that still hang don't keep the job open
