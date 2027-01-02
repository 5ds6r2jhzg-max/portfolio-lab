"""Run by GitHub on a schedule: collects closing prices, company and fund background, inflation, rates and headlines in market.json."""
import builtins, csv, datetime as dt, email.utils, functools, io, json, math, os, re, sys, threading, time, urllib.error, urllib.parse, urllib.request, zoneinfo
import xml.etree.ElementTree as ET

NOW = dt.datetime.now(dt.timezone.utc)
START = time.monotonic()
PRICES_UNTIL, BACKGROUND_UNTIL, WEB_UNTIL = 7 * 60, 10 * 60, 13 * 60      # seconds since the start; GitHub stops the job after 35 minutes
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
BONDS_UNTIL, COMPANIES_UNTIL = 10 * 60, 25 * 60
# The 200 largest companies of the S&P 500 by weight, in that order (slickcharts.com, read on 1 January 2027; Alphabet has two kinds of shares). Those in COMPANIES are not repeated.
# New ones are collected in this order. The ranking moves: read it again about once a year.
SP500 = '''GOOGL XOM JNJ MA ABBV COST PANW CVX KO PG GE ORCL MRK HD UNH ANET PM RTX CRWD TMO IBM CAT TXN NFLX MS AMGN WFC GS LIN DIS AMAT DELL LRCX VZ GEV MCD GILD AXP ABT PEP WELL APH C TMUS
KLAC NEE UNP BLK QCOM ADI DHR DE COP T APP SCHW FTNT TJX PFE ISRG LMT MRVL CB ACN STX SPGI PGR VRTX WDC MO MCK ETN BA ADP PLD CRM SBUX LOW UBER PH CME MDT
BMY SYK NEM BKNG SO HCA REGN VLO ABNB EQIX MPC MRNA MAR GD CVS PSX MRSH ICE COF PWR DUK UPS CMCSA MMM WM SNDK HWM CEG MSI BNY WMB AMT CSX CTAS GLW BX EMR MNST NOW ELV ECL JCI NOC
TT MCO FCX USB SHW KKR MDLZ RCL PNC ADBE TRV HLT ITW EOG SNPS GM RSG DASH CL KMI NSC CDNS AJG DDOG INTU FDX HON ORLY TGT SPG CI COR TDG AON SLB VRT URI MPWR AEP TRGP APO BSX NXPI
GWW CAH ALL APD HPE LNG NDAQ DLR HOOD ROST NUE KMB BE CMI'''.split()
# Large listed companies by country, chosen by hand; the pages order them by market value. The country comes from Yahoo.
LARGE = '''ORCL MA XOM JNJ NFLX SAP.DE SIE.DE ALV.DE DTE.DE MUV2.DE RHM.DE MBG.DE BMW.DE VOW3.DE ENR.DE DB1.DE BAS.DE IFX.DE DBK.DE
MC.PA RMS.PA OR.PA SU.PA TTE.PA SAN.PA AI.PA SAF.PA BNP.PA EL.PA CS.PA DG.PA HO.PA ASML.AS PRX.AS AIR.PA INGA.AS ADYEN.AS HEIA.AS STLAM.MI AD.AS WKL.AS PHIA.AS
ISP.MI UCG.MI ENEL.MI ENI.MI G.MI RACE.MI LDO.MI PST.MI TRN.MI PRY.MI SRG.MI MONC.MI TIT.MI BAMI.MI ITX.MC SAN.MC BBVA.MC IBE.MC CABK.MC FER.MC AENA.MC ELE.MC TEF.MC AMS.MC REP.MC
AZN.L SHEL.L HSBA.L ULVR.L RR.L BATS.L RIO.L BP.L GSK.L BA.L REL.L NG.L BARC.L LSEG.L DGE.L LLOY.L NESN.SW NOVN.SW RO.SW ROP.SW UBSG.SW ZURN.SW CFR.SW ABBN.SW HOLN.SW SREN.SW LONN.SW
7203.T 8306.T 6758.T 9984.T 6501.T 9983.T 8035.T 6861.T 9432.T 7974.T 8316.T 4063.T 0700.HK 9988.HK 1398.HK 0939.HK 601288.SS 600519.SS 0857.HK 3690.HK 300750.SZ 1211.HK 1810.HK 0941.HK 3988.HK PDD
005930.KS 000660.KS 373220.KS 207940.KS 005380.KS 000270.KS 035420.KS 068270.KS 105560.KS 2317.TW 2454.TW 2308.TW 2882.TW
RELIANCE.NS HDFCBANK.NS TCS.NS BHARTIARTL.NS ICICIBANK.NS SBIN.NS INFY.NS HINDUNILVR.NS ITC.NS LT.NS RY.TO SHOP.TO TD.TO ENB.TO BN.TO BMO.TO CNQ.TO CP.TO CNR.TO BNS.TO
CBA.AX BHP.AX CSL.AX NAB.AX WBC.AX ANZ.AX MQG.AX WES.AX GMG.AX FMG.AX PETR4.SA VALE3.SA ITUB4.SA BBDC4.SA ABEV3.SA BBAS3.SA WEGE3.SA BPAC11.SA WALMEX.MX GMEXICOB.MX AMXB.MX FEMSAUBD.MX GFNORTEO.MX CEMEXCPO.MX
NPN.JO FSR.JO GFI.JO SBK.JO ANG.JO CPI.JO NOVO-B.CO DSV.CO MAERSK-B.CO DANSKE.CO INVE-B.ST ATCO-A.ST VOLV-B.ST SEB-A.ST ERIC-B.ST EQNR.OL DNB.OL KOG.OL TEL.OL NDA-FI.HE NOKIA.HE KNEBV.HE SAMPO.HE
ABI.BR KBC.BR UCB.BR ARGX.BR EBS.VI VER.VI OMV.VI EDP.LS GALP.LS JMT.LS CRH ACN RYAAY ETE.AT EUROB.AT ALWN.AT PKO.WA PKN.WA PZU.WA 2222.SR 1120.SR 1299.HK 0388.HK D05.SI O39.SI U11.SI
TEVA CHKP LUMI.TA BBCA.JK BBRI.JK YPF GGAL THYAO.IS KCHOL.IS ASELS.IS'''.split()
# Governments in the exchange's lists: country -> how the names of its bonds begin
STATES = {'Germany': r'(Bund|Bobl|Schatz)', 'France': r'(Oat|Btan|France)', 'Italy': r'(Btp|Bot|Cct|Ctz|Republic Of Italy|Italy)', 'Spain': r'(Obligaciones|Bonos|Spain|Espa)', 'Netherlands': r'Netherlands', 'Belgium': r'Belgium',
          'Austria': r'Austria', 'Portugal': r'(Portugal|Obrigacoes)', 'Greece': r'(Ggb|Greece|Hellenic)', 'Ireland': r'(Ireland|Irish)', 'Finland': r'Finland', 'Slovakia': r'Slovak', 'Slovenia': r'Slovenia', 'Croatia': r'Croatia',
          'Lithuania': r'Lithuania', 'Latvia': r'Latvia', 'Estonia': r'Estonia', 'Cyprus': r'Cyprus', 'Bulgaria': r'Bulgaria', 'Romania': r'Romania', 'Hungary': r'Hungary', 'Poland': r'Poland', 'Czechia': r'Czech', 'United States': r'Usa\b',
          'United Kingdom': r'(Uk|Gilt|United Kingdom|Treasury|Great Britain)\b', 'Turkey': r'Turkey', 'Mexico': r'(Mexico|Messico)', 'Brazil': r'(Brazil|Brasile)', 'South Africa': r'(South Africa|Sudafrica)', 'Indonesia': r'Indonesia',
          'Colombia': r'Colombia', 'Chile': r'Chile', 'Israel': r'Israel', 'Sweden': r'Sweden', 'Norway': r'Norway', 'Denmark': r'Denmark', 'Switzerland': r'(Swiss|Switzerland)', 'Canada': r'Canada', 'Australia': r'Australia'}
COUNTRIES = '''^GSPC 000300.SS ^TWII ^KS11 ^N225 ^HSI ^NSEI ^GDAXI ^FCHI FTSEMIB.MI ^AEX ^IBEX ^FTSE ^SSMI ^GSPTSE ^AXJO ^STOXX
^STI ^BFX ^ATX ^ISEQ PSI20.LS ^OMXH25 ^OMX OSEBX.OL ^OMXC25 WIG20.WA ^BVSP ^MXX ^TA125.TA ^TASI.SR ^J203.JO XU100.IS ^JKSE ^MERV'''.split()
# Where Yahoo has almost no days under the usual ticker: other tickers to try, each with the name it then gets
INSTEAD = {'000300.SS': [('399300.SZ', ''), ('510300.SS', 'CSI 300, as a fund (Huatai-PineBridge)'), ('ASHR', 'CSI 300, as a fund in US dollars')], '^OMXH25': [('^OMXHPI', 'OMX Helsinki, all shares')],
           '^OMXC25': [('^OMXC20', 'OMX Copenhagen 20')], '^STI': [('ES3.SI', 'Straits Times, as a fund')], '^ISEQ': [('EIRL', 'Irish shares, as a fund in US dollars')], 'PSI20.LS': [('^PSI20', '')],
           'WIG20.WA': [('ETFBW20TR.WA', 'WIG20, as a fund')], 'OSEBX.OL': [('^OSEAX', 'Oslo, all shares'), ('OBX.OL', 'OBX')], '^J203.JO': [('STX40.JO', 'FTSE/JSE Top 40, as a fund'), ('EZA', 'South African shares, as a fund in US dollars')],
           '^MERV': [('M.BA', ''), ('ARGT', 'Argentine shares, as a fund in US dollars')], 'MEUD.PA': [('LYP6.DE', '')],
           '^TASI.SR': [('KSA', 'Saudi shares, as a fund in US dollars')], '^TA125.TA': [('TA35.TA', 'TA-35'), ('EIS', 'Israeli shares, as a fund in US dollars')]}
LAB_INDICES = '^NDX BTC-USD'.split()
SECTORS = 'technology financial-services healthcare consumer-cyclical communication-services industrials consumer-defensive energy basic-materials real-estate utilities'.split()
FEEDS = [('ECB', 'https://www.ecb.europa.eu/rss/press.html'), ('Federal Reserve', 'https://www.federalreserve.gov/feeds/press_all.xml'),
         ('BBC Business', 'https://feeds.bbci.co.uk/news/business/rss.xml'), ('BBC World', 'https://feeds.bbci.co.uk/news/world/rss.xml')]
FRED = 'https://fred.stlouisfed.org/graph/fredgraph.csv?id='
FRED_SERIES = ['CP0000EZ19M086NEST', 'CPIAUCSL', 'INDIRLTLT01STM'] + [f'IRLTLT01{c}M156N' for c in 'US GB JP CH CA AU KR NO MX IL ZA NZ CL DE IT FR ES'.split()]
MONTHLY = 'PURAN PCOALAU PNICK PZINC PIORECR PALUM'.split()      # monthly prices of commodities in dollars, from the IMF: uranium, coal, nickel, zinc, iron ore, aluminium
STAND_IN = {'CC=F': 'CJ=F'}                                       # Yahoo has one day of cocoa under its usual sign; the second contract ends at the same price
OECD = 'https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_FINMARK,/.M.IRLT+IRSTCI.PA.....?startPeriod=2006-01&format=csv'
INFO = ('quoteType longName shortName currency currentPrice regularMarketPrice previousClose dividendRate trailingAnnualDividendRate longBusinessSummary sector industry country website '
        'fiftyTwoWeekLow fiftyTwoWeekHigh totalAssets category fundFamily netExpenseRatio fullTimeEmployees marketCap trailingPE forwardPE priceToBook profitMargins revenueGrowth '
        'returnOnEquity beta financialCurrency sharesOutstanding impliedSharesOutstanding floatShares heldPercentInsiders heldPercentInstitutions totalRevenue netIncomeToCommon grossMargins operatingMargins ebitda totalDebt totalCash '
        'freeCashflow operatingCashflow trailingEps forwardEps enterpriseValue enterpriseToEbitda debtToEquity priceToSalesTrailing12Months payoutRatio fiftyTwoWeekChange 52WeekChange targetMeanPrice targetLowPrice targetHighPrice numberOfAnalystOpinions recommendationKey').split()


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


def asked():
    """What the app asked for, from asked.txt: ({ticker: ISIN or ''}, [ISIN-MARKET of bonds])."""
    try:
        lines = open('asked.txt', encoding='utf-8').read().split('\n')
    except OSError:
        return {}, []
    shares, bonds = {}, []
    for x in lines[:200]:
        w = x.split('#')[0].split()
        if w and re.fullmatch(r'[A-Z]{2}[A-Z0-9]{9}\d-(MOTX|ETLX)', w[0]):
            bonds.append(w[0])
        elif w and re.fullmatch(r'[A-Z0-9^][A-Z0-9.\-=^]{0,14}', w[0]):
            shares[w[0]] = w[1] if len(w) > 1 else ''
    return shares, bonds


def by_isin(isin, like):
    """Another Yahoo ticker of the same security, on the exchange asked for if possible."""
    q = json.loads(within(20, get, f'https://query2.finance.yahoo.com/v1/finance/search?q={isin}&quotesCount=8&newsCount=0', 15)).get('quotes') or []
    found = [x['symbol'] for x in q if x.get('symbol')]
    end = like.rpartition('.')[2] if '.' in like else ''
    return next((s for s in found if '.' in s and s.rpartition('.')[2] == end), None) or (found[0] if found else None)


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
    m = d['meta']
    try:                                                   # the time at the exchange on that very day: futures and currencies are stamped at midnight, and gmtoffset is only that of today
        zone = zoneinfo.ZoneInfo(m['exchangeTimezoneName'])
    except Exception:  # noqa: BLE001
        zone = dt.timezone(dt.timedelta(seconds=m.get('gmtoffset') or 0))
    day = lambda t: dt.datetime.fromtimestamp(t, zone).date().isoformat()  # noqa: E731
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


def without_slips(rows):
    """Leaves out days on which the source is off by a factor of five or more and then comes back, such as cents taken for rand. A price below zero is no such slip: US oil had one."""
    rows = [r for r in rows if r[1] and r[1] == r[1]]
    out = []
    for i, r in enumerate(rows):
        if out and r[1] > 0 and not .2 < r[1] / out[-1][1] < 5 and any(.5 < x[1] / out[-1][1] < 2 for x in rows[i + 1:i + 9]):
            continue
        out.append(r)
    return out


def closes(ticker, now=NOW):
    busy, ticker = False, STAND_IN.get(ticker, ticker)
    for source in (from_chart, from_library):
        try:
            raw, div, split, md = within(25, source, ticker)
            raw = without_slips(raw)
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
    ticker = STAND_IN.get(ticker, ticker)
    m = json.loads(within(20, get, f'https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(ticker)}?range=1d&interval=1d', 15))['chart']['result'][0]['meta']
    when = m['regularMarketTime']
    return {'p': float(m['regularMarketPrice']), 't': when, 'd': dt.datetime.fromtimestamp(when + m.get('gmtoffset', 0), dt.timezone.utc).date().isoformat(), 'c': m.get('currency') or ''}


OTHER_EXCHANGES = ('SG', 'MU', 'F')      # Stuttgart, Munich, Frankfurt floor: the same shares and funds, traded longer than on Xetra


def live():
    """The latest price of each line in tickers.txt, for the dashboard during the day. Where Xetra is closed, the newest
    price of the same security on another German exchange is written down too, if it is close to the one on Xetra."""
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
    listed += [(t, t, 'asked') for t in list(asked()[0])[:40] if t not in {x[0] for x in listed}]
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
                out[t] = {**x, 'at': place, 'x': [main['p'], main['t'], main['d']]}       # the app decides which of the two fits the rest of the portfolio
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


def commodity_prices(web):
    """Averages of each month from the International Monetary Fund. Kept in the shape of FRED's files, which the app reads; what cannot be had stays as it was."""
    for s in MONTHLY:
        try:
            text = within(40, get, f'https://api.imf.org/external/sdmx/2.1/data/IMF.RES,PCPS/G001.{s}.USD.M?startPeriod=2017-12', 30).decode()
            got = {}
            for tag in re.findall(r'<Obs [^>]*>', text):
                m, v = re.search(r'TIME_PERIOD="(\d{4})-M(\d\d)"', tag), re.search(r'OBS_VALUE="([\d.]+)"', tag)
                if m and v:
                    got[f'{m[1]}-{m[2]}'] = float(v[1])
            if len(got) < 24:
                raise ValueError(f'only {len(got)} months')
            web[f'fred.stlouisfed.org?{s}USDM'] = as_csv(got)
            print(s, len(got), 'months, latest', max(got), round(got[max(got)], 2))
        except Exception as e:
            print(s, 'IMF', type(e).__name__, str(e)[:120])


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


def slim_news(n):
    """Only what the page shows: title, link, day and publisher."""
    c = n.get('content') or n
    link = (c.get('canonicalUrl') or {}).get('url') or (c.get('clickThroughUrl') or {}).get('url') or c.get('link')
    who = c.get('provider')
    return {'content': {'title': c.get('title'), 'pubDate': c.get('pubDate') or c.get('displayTime'), 'canonicalUrl': {'url': link}, 'provider': {'displayName': who.get('displayName') if isinstance(who, dict) else c.get('publisher')}}}


# Yahoo gives no profile of this one: from the company's report for the year to March 2026 and its number of shares
HAND = {'MQG.AX': {'sector': 'Financial Services', 'industry': 'Capital Markets', 'country': 'Australia', 'website': 'https://www.macquarie.com', 'financialCurrency': 'AUD', 'sharesOutstanding': 381140000, 'netIncomeToCommon': 4847000000, 'totalRevenue': 19477000000,
                   'longBusinessSummary': 'Macquarie Group is an Australian financial group with four parts: commodities and global markets, asset management, banking and financial services, and Macquarie Capital. About two thirds of its income comes from outside Australia.'}}


def gaps(i):
    """Market value and price / earnings worked out where Yahoo leaves them out but gives the parts."""
    price, same = i.get('currentPrice') or i.get('regularMarketPrice'), i.get('currency') == i.get('financialCurrency')
    n = i.get('impliedSharesOutstanding') or i.get('sharesOutstanding')
    if not n and same and i.get('netIncomeToCommon') and (i.get('trailingEps') or 0) > 0:
        n = i['netIncomeToCommon'] / i['trailingEps']
    if price and n and not i.get('marketCap') and same:
        i['marketCap'] = round(price * n)
    if i.get('marketCap') and same and (i.get('netIncomeToCommon') or 0) > 0 and not i.get('trailingPE'):
        i['trailingPE'] = round(i['marketCap'] / i['netIncomeToCommon'], 2)


def real_ticker(t):
    """The lists inside funds name some shares in their own way: 00939 is 0939.HK, 005935 is 005935.KS."""
    if re.fullmatch(r'0\d{4}', t):
        return f'{int(t):04d}.HK'
    if re.fullmatch(r'\d{6}(\.KQ)?', t):
        return t[:6] + '.KS'
    return t


def linked(info, sectors):
    """Every company that a page of a fund or a sector links to, as {name there: Yahoo ticker}."""
    rows = [r for x in info.values() for r in (x.get('fund') or {}).get('top') or []] + [r for s in sectors.values() for r in s.get('top') or []]
    return {t: real_ticker(t) for t, name, _ in rows if t and not re.search(r'cash|agency|treasury', name or '', re.I) and re.fullmatch(r'[A-Z0-9][A-Z0-9.\-]{0,14}', t)}


def background(ticker, short_one=False):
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
    if out.get('info') and not out['info'].get('sector') and ticker in HAND:
        out['info'] = {**HAND[ticker], **out['info']}
    gaps(out.get('info', {}))
    kind = out.get('info', {}).get('quoteType')
    if short_one:
        if out.get('info', {}).get('longBusinessSummary'):
            out['info']['longBusinessSummary'] = re.sub(r'\s+\S*$', '…', out['info']['longBusinessSummary'][:700]) if len(out['info']['longBusinessSummary']) > 700 else out['info']['longBusinessSummary']
    else:
        part('news', lambda: [slim_news(n) for n in (t.news or [])[:8]])
    if kind == 'EQUITY':
        part('calendar', lambda: {k: [str(x) for x in v] if isinstance(v, (list, tuple)) else str(v) for k, v in (t.calendar or {}).items() if 'Date' in k})

        def results():
            df = t.income_stmt
            names = [n for n in ('Total Revenue', 'Operating Revenue', 'Net Income', 'Net Income Common Stockholders') if n in df.index]
            return {'cols': [str(c)[:10] for c in df.columns], 'names': names, 'rows': [[num(x) for x in df.loc[n]] for n in names]} if names else None
        part('results', results)

        def holders():
            h = t.institutional_holders
            if h is None or not len(h):
                return None
            share = next((c for c in h.columns if c.lower().replace(' ', '') in ('pctheld', '%out')), None)
            return [[str(x.get('Holder')), num(x.get(share)) if share else None, num(x.get('Shares')), str(x.get('Date Reported'))[:10]] for _, x in h.head(10).iterrows()]
        part('holders', holders)

        def funds():
            h = t.mutualfund_holders
            if h is None or not len(h):
                return None
            share = next((c for c in h.columns if c.lower().replace(' ', '') in ('pctheld', '%out')), None)
            return [[str(x.get('Holder')), num(x.get(share)) if share else None, num(x.get('Shares')), str(x.get('Date Reported'))[:10]] for _, x in h.head(10).iterrows()]
        part('funds', funds)

        def people():
            h = t.insider_roster_holders
            if h is None or not len(h):
                return None
            rows = [[str(x.get('Name') or '').strip(), str(x.get('Position') or '').strip(), (num(x.get('Shares Owned Directly')) or 0) + (num(x.get('Shares Owned Indirectly')) or 0),
                     max(str(x.get('Position Direct Date') or '')[:10], str(x.get('Position Indirect Date') or '')[:10]).replace('NaT', '')] for _, x in h.iterrows()]
            return sorted((r for r in rows if r[0] and r[2] > 0), key=lambda r: -r[2])[:10] or None
        part('people', people)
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


def bond_history(sym, page=True):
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
        if not page:
            raise LookupError('no prices')
    except Exception as e:
        if not page:
            raise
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
            new = None
            if sym in asked()[1] and isin not in out:        # a bond asked for may trade on the other market
                try:
                    new = within(45, bond_history, f"{isin}-{'ETLX' if sym.endswith('MOTX') else 'MOTX'}")
                except Exception:
                    pass
            if not new:
                misses += sym not in asked()[1]
                print(' ', sym, str(e)[:100])
                continue
        had = out.get(isin) or {'d': [], 'c': []}
        both = {**dict(zip(had['d'], had['c'])), **dict(zip(new['d'], new['c']))}
        days = sorted(both)[-560:]
        out[isin] = {'d': days, 'c': [both[d] for d in days], 'src': new['src']}
        time.sleep(.5)
    print(f'bonds after {time.monotonic() - START:.0f} seconds: {len(out)} of {len(BONDS)}, last {max([x["d"][-1] for x in out.values()] or ["never"])}')
    return out


def text_of(html):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html.replace('&nbsp;', ' ').replace('&amp;', '&').replace('&#39;', "'").replace('&egrave;', 'e')))


ROW = re.compile(r"\b([A-Z]{2}[A-Z0-9]{9}\d)\b (?:- )?([A-Z][^:]{3,70}?) (?:Ultimo(?: Prezzo)?: ?([\d.,]*) ?Cedola: ?[\d.,]* ?Scadenza: ?|(?:([\d.,]{4,}) )?(?:[\d.,]+ )?)(\d{2}/\d{2}/\d{4})")


def rows_of(text):
    """ISIN -> (description, last price, maturity) from a list page of Borsa Italiana."""
    out = {}
    for isin, name, p1, p2, day in ROW.findall(text):
        if re.search(r'[A-Z]{2}[A-Z0-9]{9}\d', name):
            continue
        px = (p1 or p2 or '').replace('.', '').replace(',', '.') if ',' in (p1 or p2 or '') else (p1 or p2)
        px = num(px) if px else None
        if px is not None and px < 15:                     # without a last price the coupon stands in its place
            px = None
        old = out.get(isin)
        if not old or (px and not old[1]):
            out[isin] = (name.strip(), px, '-'.join(reversed(day.split('/'))))
    return out


def terms_of(isin, name, maturity, land):
    """What the name says: coupon, how it pays, currency. None when it is no bond of this kind."""
    pc = re.search(r'(\d+(?:[.,]\d+)?) ?%', name)
    low = name.lower()
    kind = ('linked' if re.search(r'btpi|btp-?i\b|obligacionesei|bonosei|bundei|bobli|oatei|oati\b|italia|infl|linked|tips|btp si|\bi/l\b', low) else 'floating' if re.search(r'cct|\bfr\b|\btv\b|float|eur ?\d?m', low) else 'steps' if re.search(r'valore|futura|piu|\bsc\b|\bmc\b|step', low)
            else 'zero' if re.search(r'strip|\bzc\b|^bot|^ctz', low) else 'plain')
    coupon = float(pc[1].replace(',', '.')) if pc else 0.0 if kind == 'zero' else None
    if kind == 'plain' and coupon is None:
        return None
    ccy = re.search(r'\b(eur|usd|gbp|chf|sek|nok|dkk|pln|try|mxn|brl|zar|aud|cad|nzd|cny|inr|idr|czk|huf|ron|ils|jpy|rub)\b', low)
    ccy = ccy[1].upper() if ccy else {'GB': 'GBP', 'US': 'USD', 'AU': 'AUD', 'CA': 'CAD', 'NZ': 'NZD'}.get(isin[:2], 'EUR')
    freq = 2 if land == 'Italy' or ccy in ('USD', 'GBP', 'AUD', 'CAD', 'NZD', 'MXN') else 1
    return {'n': name, 'land': land, 'ccy': ccy, 'cp': coupon, 'f': freq, 'm': maturity, 'k': kind, 'green': bool(re.search('green', low))}


def state_bonds():
    """Every bond of a government in the lists of MOT and EuroTLX. Looked up once a week."""
    base, out, seen = 'https://www.borsaitaliana.it/borsa/obbligazioni/', {}, 0
    for path, mic, last in (('mot/btp/lista.html?&page=', 'MOTX', 15), ('mot/bot/lista.html?&page=', 'MOTX', 4), ('mot/cct/lista.html?&page=', 'MOTX', 4), ('mot/euro-obbligazioni/lista.html?page=', 'MOTX', 90), ('eurotlx/ricerca-avanzata/risultati.html?page=', 'ETLX', 130)):
        before, misses, n = None, 0, 0
        for page in range(1, last + 1):
            if left(LISTS_UNTIL) < 0 or misses >= 3:
                break
            try:
                rows = rows_of(text_of(within(20, get, f'{base}{path}{page}', 15).decode('utf-8', 'replace')))
            except Exception as e:
                misses += 1
                print(' ', path, page, type(e).__name__, str(e)[:80])
                continue
            misses = 0 if rows else misses + 1
            if not rows or set(rows) == before:
                if set(rows) == before:
                    break
                continue
            before, seen = set(rows), seen + len(rows)
            for isin, (name, px, day) in rows.items():
                land = next((k for k, v in STATES.items() if re.match(v, name, re.I)), None)
                if not land or isin in out or day <= NOW.date().isoformat():
                    continue
                t = terms_of(isin, name, day, land)
                if t:
                    out[isin] = {**t, 'mic': mic, **({'px': px, 'at': NOW.date().isoformat()} if px else {})}
                    n += 1
            if mic == 'ETLX' and min(rows) >= 'XS':
                break
            time.sleep(.2)
        print(f'  list {path.split("?")[0]}: {n} government bonds, up to page {page}')
    count = {}
    for x in out.values():
        count[x['land']] = count.get(x['land'], 0) + 1
    print(f'government bonds after {time.monotonic() - START:.0f} seconds: {len(out)} of {seen} rows', count)
    return out


LISTS_UNTIL = 7 * 60


def thin(days, close):
    """Every day of the last three months, before that one day a week."""
    cut, keep = (NOW.date() - dt.timedelta(days=90)).isoformat(), {}
    for d, c in zip(days, close):
        keep[d if d >= cut else dt.date.fromisoformat(d).isocalendar()[:2]] = (d, c)
    both = sorted(keep.values())
    return [d for d, _ in both], [c for _, c in both]


def governments(old):
    """The bonds of governments with their closing prices. {'day': of the lists, 'b': {isin: {...}}}"""
    have, day = dict(old.get('b') or {}), old.get('day') or ''
    if not have or day < (NOW.date() - dt.timedelta(days=6)).isoformat():
        new = state_bonds()
        if len(new) > max(40, len(have) * .6):
            have, day = {k: {**v, **{x: have[k][x] for x in ('d', 'c', 'asked') if x in have.get(k, {})}} for k, v in new.items()}, NOW.date().isoformat()
    for isin, x in have.items():                         # the names are read anew each time, so a better reading counts at once
        x.update(terms_of(isin, x['n'], x['m'], x['land']) or {})
    misses, done = 0, 0
    for isin in sorted(have, key=lambda k: (have[k].get('asked') or '', abs(10 - (dt.date.fromisoformat(have[k]['m']) - NOW.date()).days / 365))):
        x = have[isin]
        if left(BONDS_UNTIL) < 0 or misses >= 8:
            break
        if x['m'] <= NOW.date().isoformat() or f'{isin}-MOTX' in BONDS or f'{isin}-ETLX' in BONDS:
            continue
        x['asked'] = NOW.isoformat(timespec='minutes')
        try:
            h = within(30, bond_history, f"{isin}-{x['mic']}", False)
            misses = 0
        except Exception as e:
            misses = misses + 1 if not isinstance(e, LookupError) else 0
            continue
        both = {**dict(zip(x.get('d') or [], x.get('c') or [])), **dict(zip(h['d'], h['c']))}
        x['d'], x['c'] = thin(sorted(both), [both[d] for d in sorted(both)])
        done += 1
        time.sleep(.15)
    print(f'government prices after {time.monotonic() - START:.0f} seconds: {done} asked, {sum(1 for x in have.values() if x.get("d"))} of {len(have)} with a history')
    return {'day': day, 'b': have}


def economies():
    """The IMF's World Economic Outlook for all countries: {code: {ISO: {year: value}}}, and the edition. The IMF's own address
    refuses automatic requests; this is the open copy of the same figures kept by DataHub."""
    out = {}
    try:
        rows = csv.DictReader(io.StringIO(within(60, get, 'https://raw.githubusercontent.com/datasets/imf-world-economic-outlook/main/data/weo-by-country.csv', 50).decode()))
        for x in rows:
            if NOW.year - 7 <= int(x['year']) <= NOW.year + 1:
                out['edition'] = x['weo_vintage']
                for code, col in (('NGDP_RPCH', 'gdp_growth'), ('PCPIPCH', 'inflation'), ('LUR', 'unemployment'), ('GGXWDG_NGDP', 'gov_debt')):
                    v = num(x[col])
                    if v is not None:
                        out.setdefault(code, {}).setdefault(x['iso3'], {})[x['year']] = v
    except Exception as e:
        print('imf', type(e).__name__, str(e)[:100])
    print('economies:', {k: len(v) for k, v in out.items()})
    return out


DAY0 = dt.date(2000, 1, 1)


def squeeze(lab):
    """Days as numbers since 2000, which takes a third of the room."""
    for x in [*((lab.get('gov') or {}).get('b') or {}).values(), *(lab.get('small') or {}).values()]:
        if x.get('d') and isinstance(x['d'][0], str):
            x['d'] = [(dt.date.fromisoformat(d) - DAY0).days for d in x['d']]


def unsqueeze(lab):
    for x in [*((lab.get('gov') or {}).get('b') or {}).values(), *(lab.get('small') or {}).values()]:
        if x.get('d') and not isinstance(x['d'][0], str):
            x['d'] = [(DAY0 + dt.timedelta(days=d)).isoformat() for d in x['d']]


def large_companies(info, small, more=()):
    """Profile, results, owners and five years of weekly prices of the large companies; the longest-waiting come first."""
    done, misses = 0, 0
    names = [t for t in dict.fromkeys([*SP500, *LARGE, *more]) if t not in COMPANIES]
    for t in sorted(names, key=lambda t: (t in small, (info.get(t) or {}).get('at') or '')):
        if left(COMPANIES_UNTIL) < 0 or misses >= 6:
            break
        try:
            got = within(45, background, t, True)
            misses = 0 if got.get('info', {}).get('quoteType') else misses + 1
            if not got.get('info', {}).get('quoteType'):
                print('  no profile', t)
                continue
            if got['info'].get('quoteType') == 'EQUITY' and not got['info'].get('sector'):        # a half answer: once more, then the older one fills the gaps
                time.sleep(2)
                again = within(45, background, t, True)
                got = again if (again.get('info') or {}).get('sector') else got
                if not got['info'].get('sector'):
                    got['info'] = {**(info.get(t, {}).get('info') or {}), **got['info']}
            info[t] = {**info.get(t, {}), **got, 'at': NOW.isoformat(timespec='minutes')}
            rows, _, _, md = within(20, from_chart, t)
            rows = without_slips(rows)
            if len(rows) < 5:                              # bought or no longer listed: no page is better than an empty one
                print('  no longer traded', t, rows[-1:])
                small.pop(t, None), info.pop(t, None)
                continue
            week = {}
            for d, c, a in rows:
                if c and c == c and d >= f'{NOW.year - 5}-{NOW:%m-%d}':
                    week[dt.date.fromisoformat(d).isocalendar()[:2]] = (d, float(f'{c:.5g}'))
            near = (NOW.date() - dt.timedelta(days=100)).isoformat()                  # the last months day by day, before that week by week
            last = [(d, float(f'{c:.6g}')) for d, c, a in rows if c and c == c]
            both = dict([*week.values(), *(x for x in last if x[0] >= near), *last[-2:]])
            was, end = small.get(t) or {'d': [], 'c': []}, max(both)
            both.update({d: c for d, c in zip(was['d'], was['c']) if d > end and .5 < c / both[end] < 2})
            small[t] = {'ccy': md.get('currency'), 'd': sorted(both), 'c': [both[d] for d in sorted(both)]}
            done += 1
        except Busy:
            misses += 2
            time.sleep(20)
        except Exception as e:
            misses += 1
            print(' ', t, type(e).__name__, str(e)[:80])
    print(f'large companies after {time.monotonic() - START:.0f} seconds: {done} asked, {sum(1 for t in names if t in small)} of {len(names)} known, without: {[t for t in names if t not in small]}')


def wikidata(q):
    req = urllib.request.Request('https://query.wikidata.org/sparql', data=urllib.parse.urlencode({'query': q, 'format': 'json'}).encode(),
                                 headers={'User-Agent': 'portfolio-lab/1.0 (https://github.com/5ds6r2jhzg-max/portfolio-lab)', 'Accept': 'application/sparql-results+json'})
    with urllib.request.urlopen(req, timeout=55) as r:
        return json.loads(r.read())['results']['bindings']


def site(url):
    return re.sub(r'^https?://(www\.)?|/.*$', '', url or '').lower()


NOBODY = re.compile(r'^(q\d+|(institutional |private |retail )?(investors?|shareholders?)|treasury (stock|shares?)|(free|public) float|public|employee stock ownership|others?)$', re.I)


def big_owners(info, old):
    """Large shareholders with their share, and founders, by name from Wikidata; the company is found by its website. Once a week.
    v: {symbol: [[name, share, date], ...]}, founders: {symbol: [name, ...]}"""
    if old.get('form') == 2 and old.get('day', '') >= (NOW.date() - dt.timedelta(days=6)).isoformat():
        return old
    sites = {}
    for t, x in info.items():
        w = site((x.get('info') or {}).get('website'))
        if w and (x.get('info') or {}).get('quoteType') == 'EQUITY':
            sites.setdefault(w, []).append(t)
    owners, founders, failed, names = {}, {}, 0, sorted(sites)
    label = 'SERVICE wikibase:label { bd:serviceParam wikibase:language "en,it,fr,de,es,mul". }'
    for k in range(0, len(names), 25):
        if left(COMPANIES_UNTIL + 90) < 0:
            failed += 1
            break
        urls = ' '.join(f'<{a}{b}{w}{c}>' for w in names[k:k + 25] for a in ('https://', 'http://') for b in ('www.', '') for c in ('', '/'))
        try:
            rows = wikidata(f"""SELECT ?w ?c ?cLabel ?owner ?ownerLabel ?share ?at WHERE {{ VALUES ?w {{ {urls} }} ?c wdt:P856 ?w . ?c p:P127 ?s . ?s ps:P127 ?owner ; pq:P1107 ?share .
              FILTER NOT EXISTS {{ ?s pq:P582 ?end }} FILTER NOT EXISTS {{ ?s wikibase:rank wikibase:DeprecatedRank }} OPTIONAL {{ ?s pq:P585 ?at }} {label} }}""")
            for x in rows:
                v, n, day = num(x['share']['value']), x['ownerLabel']['value'], x.get('at', {}).get('value', '')[:10]
                # generic entries, the company itself, crumbs and anything older than five years are left out
                if not v or not .005 <= v < 1 or NOBODY.match(n) or n == x['cLabel']['value'] or (day and day < f'{NOW.year - 5}-01-01'):
                    continue
                for t in sites.get(site(x['w']['value']), []):
                    # in the United States the official filings are better, and Wikidata often gives votes instead of shares
                    if (info[t].get('info') or {}).get('country') != 'United States':
                        owners.setdefault(t, {}).setdefault(x['c']['value'], {}).setdefault(n, []).append((day, v))
            for x in wikidata(f"""SELECT DISTINCT ?w ?f ?fLabel WHERE {{ VALUES ?w {{ {urls} }} ?c wdt:P856 ?w ; wdt:P112 ?f . ?f wdt:P31 wd:Q5 . {label} }}"""):
                n = x['fLabel']['value']
                for t in sites.get(site(x['w']['value']), []):
                    if not NOBODY.match(n) and n not in founders.setdefault(t, []):
                        founders[t].append(n)
        except Exception as e:
            failed += 1
            print('wikidata', k, type(e).__name__, str(e)[:100])
            time.sleep(5)
        time.sleep(1.5)
    best = {}
    for t, companies in owners.items():
        most = max(companies.values(), key=len)                  # one website can belong to several entries
        rows = sorted(([n, round(max(l)[1], 4), max(l)[0]] for n, l in most.items()), key=lambda r: -r[1])
        if sum(r[1] for r in rows) <= 1.001:
            best[t] = rows[:10]
    founders = {t: l[:6] for t, l in founders.items() if l}
    print(f'big owners after {time.monotonic() - START:.0f} seconds: {len(best)} companies, founders of {len(founders)}, {len(names)} websites, {failed} questions failed')
    if failed and old.get('form') == 2:
        best, founders = {**(old.get('v') or {}), **best}, {**(old.get('founders') or {}), **founders}
    return {'form': 2, 'day': NOW.date().isoformat() if not failed else '', 'at': NOW.date().isoformat(), 'v': best, 'founders': founders}


def dollars(info):
    """How many units of each currency one dollar buys, for comparing company values."""
    out = {'USD': 1.0}
    for c in sorted({{'GBp': 'GBP', 'ZAc': 'ZAR', 'ILA': 'ILS'}.get(k, k) for x in info.values() for k in (x.get('info', {}).get('currency'), x.get('info', {}).get('financialCurrency')) if k} - {'USD'}):
        try:
            out[c] = quote(f'{c}=X')['p']
        except Exception as e:
            print('rate', c, str(e)[:80])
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
        out[t] = {k: s[k] for k in ('name', 'full', 'type', 'group', 'currency', 'div', 'split')} | ({'instead': s['instead']} if s.get('instead') else {}) | {'c': c}
        if any(x and abs(x / y - 1) > 1e-5 for x, y in zip(a, c)):
            out[t]['a'] = a
    return dates, out


def main():
    try:
        old = json.loads(get(f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/data/market.json"))
    except Exception:
        old = {}
    lab_old = old.get('lab') or {}
    unsqueeze(lab_old)
    mine = tickers(open('tickers.txt', encoding='utf-8').read())
    isins, more_bonds = asked()
    mine += [(t, t, 'asked') for t in isins if t not in {x[0] for x in mine}]
    BONDS.extend(b for b in more_bonds if b not in BONDS)
    listed = {t for t, _, _ in mine}
    extra = [(t, t, 'extra') for t in dict.fromkeys(LAB_INDICES + FUNDS + BOND_FUNDS + COMPANIES + COUNTRIES) if t not in listed]
    known = {t for t, x in old.get('series', {}).items() if 'div' in x}
    extra.sort(key=lambda x: x[0] in known)               # what was never loaded comes first, so gaps close run by run
    series, failed, pauses, real = {}, [], 0, {}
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
        if s is None and isins.get(t) and t not in known and pauses < 3:
            try:                                             # the ticker is wrong, but the ISIN may lead to the right one
                other = by_isin(isins[t], t)
                s = closes(other) if other else None
                real[t] = other
                print(t, isins[t], '->', other)
            except Exception as e:
                print(t, 'by ISIN', type(e).__name__, str(e)[:100])
        if s is None and t in INSTEAD and t not in known:
            for other, called in INSTEAD[t]:
                try:
                    x = closes(other)
                except Exception:
                    continue
                if x and len(x['rows']) > 200:
                    print(t, '->', other)
                    s = {**x, 'full': called or x.get('full'), 'instead': called, 'type': 'INDEX' if t in COUNTRIES else x['type']}
                    break
        if s is None:
            failed.append(t)
            if t not in known:
                continue
            k = old['series'][t]
            s = {**k, 'rows': {d: (c, a) for d, c, a in zip(old['dates'], k['c'], k.get('a') or k['c']) if c}, 'long': lab_old.get('long', {}).get(t) or {'d': [], 'c': []}}
        else:
            if len(s['rows']) < (900 if t == 'MEUD.PA' else 200):
                for other, called in INSTEAD.get(t, []):
                    try:
                        x = closes(other)
                    except Exception as e:
                        print(t, '->', other, type(e).__name__)
                        continue
                    if x and len(x['rows']) > max(200, 1.5 * len(s['rows'])):
                        print(t, '->', other)
                        s = {**x, 'full': called or s.get('full'), 'instead': called, 'type': 'INDEX' if t in COUNTRIES else x['type']}
                        break
            print(t, len(s['rows']), 'days, last', max(s['rows']))
            time.sleep(.3)
        k = old.get('series', {}).get(t)
        if k and s['rows'] and not s.get('instead'):       # for some hours after midnight the source can lack the last day, which an earlier run already had
            end = max(s['rows'])
            for d, c, a in zip(old['dates'], k['c'], k.get('a') or k['c']):
                if c and d > end and .5 < c / s['rows'][end][0] < 2:
                    s['rows'][d] = (c, a)
        series[t] = {**s, 'name': name if group != 'extra' and name != t else s.get('full') or t, 'group': group}
    print(f'prices after {time.monotonic() - START:.0f} seconds: {len(series)} loaded, {len(failed)} not')
    if not any(t in series for t in listed):
        sys.exit('No prices were loaded. The last file stays. The lines above say why.')
    dates, packed = pack(series)
    lab = {'long': {t: s['long'] for t, s in series.items() if s['long']['d']}, 'info': {}, 'sectors': {}, 'web': {}}
    lab['info'], lab['sectors'] = dict(lab_old.get('info') or {}), dict(lab_old.get('sectors') or {})
    todo = dict.fromkeys([t for t, _, g in mine if g in ('holding', 'index', 'asked')] + COMPANIES + BOND_FUNDS + ['XGLE.DE'] + [t for t, s in series.items() if s['type'] in ('ETF', 'MUTUALFUND')])
    misses = 0
    for t in sorted(todo, key=lambda t: t in lab['info']):
        if left(BACKGROUND_UNTIL) < 0 or misses >= 4:
            break
        got = background(real.get(t, t))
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
    fred = 0
    for name, url, tidy in web:
        if left(WEB_UNTIL) < 0:
            break
        if name.startswith('fred') and (fred >= 2 or 'IRLT' in name and lab['web'].get('sdmx.oecd.org')):
            continue                                       # FRED often hangs; the OECD's file holds the same yields
        try:
            lab['web'][name] = tidy(within(40, get, url, 30).decode())
        except Exception as e:
            print(name, str(e)[:120])
            fred += name.startswith('fred')
    consumer_prices(lab['web'])
    commodity_prices(lab['web'])
    lab['bonds'], lab['stability'] = bond_prices(lab_old.get('bonds') or {}), stability() or lab_old.get('stability') or {}
    lab['gov'] = governments(lab_old.get('gov') or {})
    lab['imf'] = {**(lab_old.get('imf') or {}), **economies()}
    lab['small'] = dict(lab_old.get('small') or {})
    names = linked(lab['info'], lab['sectors'])
    lab['alias'] = {t: r for t, r in names.items() if t != r}
    large_companies(lab['info'], lab['small'], [r for r in names.values() if r not in series])
    gone = [t for t in lab['small'] if t not in {*SP500, *LARGE, *names.values()} and (lab['info'].get(t) or {}).get('at', '') < (NOW - dt.timedelta(days=30)).isoformat()]
    for t in gone:                                         # no page links to it any more
        lab['small'].pop(t), lab['info'].pop(t, None)
    lab['owners'] = big_owners(lab['info'], lab_old.get('owners') or {})
    lab['usd'] = {**(lab_old.get('usd') or {}), **dollars(lab['info'])}
    out = {'updated': NOW.isoformat(timespec='minutes'), 'source': 'Yahoo Finance, daily closes', 'dates': dates, 'series': packed, 'failed': [t for t in failed if t in listed] + [b for b in more_bonds if b.split('-')[0] not in lab['bonds'] and not (lab['gov'].get('b') or {}).get(b.split('-')[0], {}).get('d')], 'lab': lab}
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
    squeeze(lab)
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
