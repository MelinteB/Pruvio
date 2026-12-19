"""Verify independent printed lines. Never fill a gap with an inferred charge."""
import re
from statistics import median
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
    # Deskew line centres before sorting. On a tilted photo the price
    # column can otherwise cross the preceding or following quantity header.
    polygons = [(line.polygon, ' '.join(line.content.split()))
                for line in pages[0].lines or []
                if line.polygon and len(line.polygon) == 8]
    if not polygons:
        return []
    slopes = [(p[3]-p[1])/(p[2]-p[0]) for p, _ in polygons
              if p[2]-p[0] > 3*abs(p[7]-p[1])]
    slope = median(slopes) if len(slopes) >= 3 else 0
    if abs(slope) > .35:
        return []
    lines = []
    for p, content in polygons:
        ys = [y-slope*x for x, y in zip(p[::2], p[1::2])]
        height = abs((ys[2]+ys[3]-ys[0]-ys[1])/2)
        lines.append((sum(ys)/4, min(p[::2]), max(p[::2]), content, height))
    lines.sort()
    left = min(row[1] for row in lines)
    right = max(row[2] for row in lines)
    cutoff = left + .68*(right-left)
    groups = []
    for y, x, end, content, height in lines:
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
                prices.append((number(price[1]), y, height))
                content = prefix
            if content and any(c.isalpha() for c in content):
                names.append((content, y, height))
    rows = []
    for qty, unit, names, prices in groups:
        if (len(names) != 1 or len(prices) != 1 or qty <= 0 or unit <= 0
                or cents(qty * unit) != cents(prices[0][0])):
            return []
        name, name_y, name_height = names[0]
        price, price_y, price_height = prices[0]
        if abs(name_y-price_y) > .75*min(name_height, price_height):
            return []
        rows.append(dict(name=name[:255], quantity=float(qty), unit_price=float(unit),
                         total_price=float(price), currency=currency))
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
