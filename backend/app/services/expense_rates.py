"""Look up archived official reference tables for expense reports only."""
from collections import OrderedDict
from datetime import date, datetime, timedelta
from decimal import Decimal
from threading import Lock
from time import monotonic
from urllib.request import Request, urlopen
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

BNR = 'https://curs.bnr.ro/files/xml/years/nbrfxrates{}.xml'
ECB = 'https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.xml'
UNAVAILABLE = 'Historical rates unavailable. Choose another date, source or manual rate.'
_cache = OrderedDict()
_lock = Lock()


def rate_day(value):
    try:
        day = date.fromisoformat(value)
        if day.isoformat() != value or day > datetime.now(ZoneInfo('Europe/Bucharest')).date():
            raise ValueError
        return day
    except (ValueError, TypeError):
        raise ValueError('Choose a valid exchange rate date no later than today.') from None


def parse_archive(stream, provider):
    # Release each day's XML nodes as soon as its quotes have been read.
    base, attr = ('RON','date') if provider == 'bnr' else ('EUR','time')
    tables = {}
    parser = ElementTree.XMLPullParser(events=('end',))
    size = 0
    while chunk := stream.read(65536):
        size += len(chunk)
        if size > 32_000_000:
            raise ValueError(UNAVAILABLE)
        parser.feed(chunk)
        for _, node in parser.read_events():
            if attr not in node.attrib or node.tag.split('}')[-1] != 'Cube':
                continue
            day = date.fromisoformat(node.attrib[attr])
            rates = {base: Decimal(1)}
            for entry in node:
                code = entry.get('currency')
                if not code or len(code)!=3 or code in rates:
                    continue
                value = (Decimal((entry.text or '').strip()) / Decimal(entry.get('multiplier','1'))
                         if provider == 'bnr' else Decimal(entry.attrib['rate']))
                if value.is_finite() and value > 0:
                    rates[code] = value
            if len(rates) < 5 or day in tables:
                raise ValueError(UNAVAILABLE)
            tables[day] = rates
            node.clear()
    parser.close()
    if not tables:
        raise ValueError(UNAVAILABLE)
    return tables


def archive(provider, year):
    url = BNR.format(year) if provider == 'bnr' else ECB
    with _lock:
        if url in _cache and _cache[url][0] > monotonic():
            _cache.move_to_end(url)
            return _cache[url][1]
        try:
            with urlopen(Request(url,headers={'User-Agent':'Pruvs/Expenses'}),timeout=10) as stream:
                tables = parse_archive(stream,provider)
        except Exception as exc:
            raise ValueError(UNAVAILABLE) from exc
        _cache[url] = (monotonic()+900, tables)
        _cache.move_to_end(url)
        while len(_cache)>8:
            _cache.popitem(last=False)
        return tables


def tables_for(provider, days):
    result = {}
    archives = {}
    for requested in sorted(days):
        for delta in range(8):
            day = requested - timedelta(days=delta)
            year = day.year if provider=='bnr' else None
            if year not in archives:
                if len(archives)>=8:
                    raise ValueError('Choose a shorter expense period or one exchange rate date.')
                archives[year] = archive(provider,year)
            if day in archives[year]:
                result[requested] = (day.isoformat(),archives[year][day])
                break
        else:
            raise ValueError(UNAVAILABLE)
    return result
