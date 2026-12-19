"""Verify independent printed lines. Never fill a gap with an inferred charge."""
import re
from decimal import Decimal, ROUND_HALF_UP

# Some providers combine the quantity header and the product on one line.
QTY = re.compile(r"^(\d{1,5}(?:[.,]\d{1,3})?)\s*(?:BUC\.?|KG|L|PCS)?\s*[x×*]\s*(\d{1,7}[.,]\d{2})(?:\s+(.+))?$", re.I)
PRICE = re.compile(r"(?<![\d.,+-])(\d{1,7}[.,]\d{2})\s*([A-F])?$", re.I)


def number(value):
    return Decimal(str(value).replace(',', '.'))


def cents(value):
    return int((number(value) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def printed_rows(pages, total, currency):
    """Match quantity, description and right-hand amount by their vertical positions."""
    if len(pages) != 1 or not total:
        return []
    lines = []
    for line in pages[0].lines or []:
        poly = line.polygon
        if poly and len(poly) >= 8:
            lines.append((sum(poly[1::2])/len(poly[1::2]), min(poly[::2]),
                          max(poly[::2]), ' '.join(line.content.split())))
    lines.sort()
    if not lines:
        return []
    left = min(row[1] for row in lines)
    right = max(row[2] for row in lines)
    cutoff = left + .68*(right-left)
    groups = []
    for y, x, end, content in lines:
        if re.match(r'^(?:SUB\s*TOTAL|TOTAL|TVA)\b', content, re.I):
            break
        match = QTY.fullmatch(content)
        if match:
            groups.append([number(match[1]), number(match[2]), [], []])
            content = match[3] or ''
        if groups and content and content.upper() not in tuple("ABCDEF"):
            qty, unit, names, prices = groups[-1]
            price = PRICE.search(content)
            if price and end >= cutoff:
                prefix = content[:price.start()].strip()
                if prefix.endswith(('-', '+')):
                    return []
                prices.append(number(price[1]))
                content = prefix
            if content and any(c.isalpha() for c in content):
                names.append(content)
    rows = []
    for qty, unit, names, prices in groups:
        if (len(names) != 1 or len(prices) != 1 or qty <= 0 or unit <= 0
                or cents(qty * unit) != cents(prices[0])):
            return []
        rows.append(dict(name=names[0][:255], quantity=float(qty), unit_price=float(unit),
                         total_price=float(prices[0]), currency=currency))
    return rows if sum(cents(r['total_price']) for r in rows) == cents(total) else []


def consistent(items, total):
    return bool(items and total and cents(total) > 0
                and sum(cents(i['total_price']) for i in items) == cents(total)
                and all(i.get('applied_adjustments') or i.get('basket_adjustment_total')
                        or i.get('line_adjustment_total') or i.get('unit_price') is None
                        or cents(number(i['quantity']) * number(i['unit_price'])) == cents(i['total_price'])
                        for i in items))


def review_number(value):
    text = str(value).strip()
    if re.fullmatch(r'[0-9]{1,3}(?:[ \u00a0\u202f][0-9]{3})+(?:[.,][0-9]*)?', text):
        text = ''.join(text.split())
    if re.fullmatch(r'[0-9]+[.,]', text):
        return text[:-1]
    if text.startswith(('.', ',')):
        return '0' + text
    return text


def reviewed_rows(rows, total, currency):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 300:
        raise ValueError('Check the number of items.')
    items = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Invalid item.')
        name = row.get('name')
        qty = review_number(row.get('quantity'))
        unit = review_number(row.get('unit_price'))
        if isinstance(name, str):
            name = ' '.join(name.split())
        if (not isinstance(name, str) or not 1 <= len(name.strip()) <= 255
                or not name.strip().isprintable()
                or not re.fullmatch(r'[0-9]{1,5}([.,][0-9]{1,3})?', qty)
                or not re.fullmatch(r'[0-9]{1,7}([.,][0-9]{1,2})?', unit)):
            raise ValueError('Check item names, quantities and unit prices.')
        cost = cents(number(qty) * number(unit))
        if cost <= 0:
            raise ValueError('Each item needs a positive amount.')
        items.append(dict(name=name.strip(), quantity=float(number(qty)),
                          unit_price=float(number(unit)), total_price=cost/100,
                          currency=currency))
    if not consistent(items, total):
        raise ValueError('Items must match the receipt total.')
    return items
