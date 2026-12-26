"""Verify independent printed lines. Never fill a gap with an inferred charge."""
import re
from statistics import median
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP

# Some providers combine the quantity header and the product on one line.
QTY = re.compile(r"^(\d{1,5}(?:[.,]\d{1,3})?)\s*(?:BUC\.?|KG|L|PCS|EA|LB|G)?\s*(?:[x×*@]|xx)\s*(\d{1,7}[.,]\d{2})(?:\s+(.+))?$", re.I)
PRICE = re.compile(r"(?<![\d.,+-])(\d{1,7}[.,]\d{2})\s*([A-F])?$", re.I)


def number(value):
    return Decimal(str(value).replace(',', '.'))


def cents(value):
    return int((number(value) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


# Restaurant tickets can print the quantity and unit price underneath the
# product, with no separate line total. Identify this table by its header.
MENU_PRICE = re.compile(
    r'(?:(.+?)\s+)?(\d{1,5}(?:[.,]\d{1,3})?)\s*[x×*]\s*'
    r'(\d{1,7}(?:[.,]\d{1,2})?)\s*(?:[A-F])?', re.I)


def _menu_rows(lines, cutoff, total, currency):
    headers = [i for i, line in enumerate(lines) if re.search(r'\bDenumire\b', line[3], re.I)]
    if not headers:
        return None
    start = headers[-1]
    y0, _, _, _, h0 = lines[start]
    header = ' '.join(t for y, _, _, t, h in lines if abs(y-y0) <= .65*max(h0,h))
    if not re.search(r'\bCant\w*\b', header, re.I) or not re.search(r'\bPre[tțţ]', header, re.I):
        return None
    rows, pending = [], None
    for y, x, end, text, h in lines[start+1:]:
        if abs(y-y0) <= .65*max(h0,h) or not text.strip(' ._-'):
            continue
        if re.match(r'^(?:SUB\s*TOTAL|TOTAL)\b',text,re.I):
            if (pending or len(rows)<2 or
                    sum(cents(r['total_price']) for r in rows) != cents(total)):
                return []
            return rows
        match = MENU_PRICE.fullmatch(text)
        if not match:
            if (pending or x >= cutoff or not any(c.isalpha() for c in text)
                    or re.search(r'\b(?:TVA|discount|reducere|bacșis|tips)\b', text, re.I)):
                return []
            pending = (text,y,h)
            continue
        name, qty, unit = match.groups()
        if end < cutoff or bool(name) == bool(pending):
            return []
        if pending:
            name, name_y, name_h = pending
            if y-name_y > 2.4*max(h,name_h) or x < cutoff - .25*(end-x):
                return []
            pending = None
        if not any(c.isalpha() for c in name) or re.search(r'\d\s*[x×*]\s*\d', name, re.I):
            return []
        qty, unit = number(qty), number(unit)
        cost = cents(qty*unit)
        if cost <= 0:
            return []
        rows.append(dict(name=name[:255], quantity=float(qty), unit_price=float(unit),
                         total_price=cost/100, currency=currency))
    return []


def _plain_rows(lines, cutoff, total, currency, items):
    """Only trust simple name/amount receipts when both columns agree on geometry."""
    if not items or any(number(i['quantity']) != 1 for i in items):
        return []
    body = []
    for line in lines:
        content = line[3]
        if re.match(r'^(?:SUB\s*TOTAL|TOTAL|TVA)\b', content, re.I):
            break
        if QTY.fullmatch(content):
            return []
        body.append(line)
    else:
        return []
    rows, used = [], set()
    for idx, (y, x, end, content, h) in enumerate(body):
        match = PRICE.search(content)
        if not match or end < cutoff:
            continue
        name = content[:match.start()].strip()
        same = [(j, t) for j, (cy, _, right, t, ch) in enumerate(body)
                if j != idx and right < x and abs(y-cy) <= .55*min(h,ch)
                and any(c.isalpha() for c in t)]
        if name:
            if same or x >= cutoff:
                return []
            source = idx
        elif len(same) == 1:
            source, name = same[0]
        else:
            return []
        if (source in used or not any(c.isalpha() for c in name)
                or re.search(r'[+-]$|\d[.,]\d{2}\s|\b(?:discount|reducere|cash|card|subtotal|tax|tva|total)\b', name, re.I)
                or re.search(r'\d\s*[x×*]\s*$', name, re.I)):
            return []
        used.add(source)
        price = number(match[1])
        if price <= 0:
            return []
        rows.append(dict(name=name[:255], quantity=1., unit_price=float(price),
                         total_price=float(price), currency=currency))
    if len(rows) < 2 or sum(cents(r['total_price']) for r in rows) != cents(total):
        return []
    if not _supported_names(rows, items):
        return []
    return rows


def _key(name):
    return ''.join(c for c in name.casefold() if c.isalnum())


def _supported_names(rows, items):
    # Only exact descriptions or the concatenation of adjacent descriptions
    # count. "Cola" alone must never validate "Cola Zero".
    names = [_key(i['name']) for i in items]
    printed = [_key(r['name']) for r in rows]
    if not all(printed):
        return False
    # A provider may collapse several consecutive names into one field.
    return (''.join(printed) == ''.join(names) or
            Counter(printed) == Counter(names))



def receipt_columns(pages, currency, items, structure):
    """Two-line supermarket format. Read left and right independently.

    A skewed right edge can cross the next quantity header. Require every
    extension to have its own printed amount before accepting the alignment.
    Non-balancing results are suggestions for review only.
    """
    if len(pages or []) != 1 or not items or any(structure.get(k) for k in (
            'basket_adjustments', 'applied_adjustments', 'unresolved_adjustments',
            'applied_basket_adjustments')):
        return []
    words = getattr(pages[0], 'words', None) or []
    if not 12 <= len(words) <= 5000:
        return []
    polys = [w.polygon for w in words if getattr(w, 'polygon', None) and len(w.polygon)==8]
    if len(polys) != len(words):
        return []
    slopes = [(p[3]-p[1])/(p[2]-p[0]) for p in polys
              if p[2]-p[0] > 3*abs(p[7]-p[1])]
    slope = median(slopes) if slopes else 0
    if abs(slope) > .35:
        return []
    # Exclude very wide headers and logos when estimating the receipt margins.
    xs = sorted(sum(p[::2])/4 for p in polys)
    split = xs[len(xs)//20]*.28 + xs[-1-len(xs)//20]*.72
    left, right = [], []
    for word,p in zip(words,polys):
        (left if sum(p[::2])/4 < split else right).append(word)
    bands = _word_lines(left,slope)
    prices = _word_lines(right,slope)
    records = []
    detail = None
    for y,_,_,text,h in bands:
        if FOOTER.match(text):
            break
        match = QTY.fullmatch(text)
        if match and not match[3]:
            if detail:
                return []
            detail = (number(match[1]), number(match[2]), y, h)
        elif detail:
            qty, unit, top, height = detail
            if (not .45*min(height,h) < y-top < 2.4*max(height,h)
                    or not any(c.isalpha() for c in text) or NON_PRODUCT.search(text)
                    or qty <= 0 or unit <= 0 or len(text)>255):
                return []
            records.append((text,qty,unit,y,h))
            detail = None
        elif records:
            return []
    else:
        return []
    if detail or not 3 <= len(records) <= 300:
        return []
    # Do not shift later rows to cover a missing price. A consistent vertical
    # displacement is allowed, but a single jumping amount is not.
    pitch = median(b[3]-a[3] for a,b in zip(records,records[1:]))
    if pitch <= 0:
        return []
    candidates = []
    for y,_,_,text,h in prices:
        if not records[0][3]-.65*pitch < y < records[-1][3]+.65*pitch:
            continue
        match = PRICE.fullmatch(text)
        if not match:
            return []
        candidates.append((y,number(match[1])))
    if len(candidates) != len(records):
        return []
    offsets = [p[0]-r[3] for p,r in zip(candidates,records)]
    offset = median(offsets)
    if any(abs(d)>.62*pitch or abs(d-offset)>.30*pitch for d in offsets):
        return []
    rows = []
    for (name,qty,unit,_,_),(_,price) in zip(records,candidates):
        if price <= 0 or cents(qty*unit) != cents(price):
            return []
        rows.append(dict(name=name,quantity=float(qty),unit_price=float(unit),
                         total_price=float(price),currency=currency))
    return rows if _supported_names(rows,items) else []

def verified_replacement(pages, total, currency, items, structure):
    """Compare names and quantities as well as money, even when the sum matches."""
    if any(structure.get(k) for k in ('basket_adjustments', 'applied_adjustments',
                                      'applied_basket_adjustments', 'unresolved_adjustments')):
        return []
    if any(i.get('applied_adjustments') or i.get('basket_adjustment_total')
           or i.get('line_adjustment_total') for i in items):
        return []
    rows = printed_rows(pages, total, currency, items)
    if not rows:
        columns = receipt_columns(pages, currency, items, structure)
        if consistent(columns, total):
            rows = columns
    if not rows or not consistent(items, total):
        return rows
    def pairs(lines):
        return sorted((_key(i['name']), number(i['quantity']), cents(i['total_price'])) for i in lines)
    if pairs(items) == pairs(rows) or len(rows) < len(items):
        return []
    # Require evidence for each printed product before replacing an otherwise
    # balanced result. A concatenated description can support two distinct rows.
    return rows if _supported_names(rows, items) else []


def _word_lines(words, slope):
    """Rebuild split or merged OCR lines using independent word boxes."""
    boxes = []
    for word in words:
        p = getattr(word, 'polygon', None)
        if not p or len(p) != 8:
            return []
        ys = [y-slope*x for x, y in zip(p[::2], p[1::2])]
        h = abs((ys[2]+ys[3]-ys[0]-ys[1])/2)
        if h <= 0:
            return []
        boxes.append((sum(ys)/4,min(p[::2]),max(p[::2]),word.content,h))
    bands = []
    for word in sorted(boxes):
        if not bands or word[0]-bands[-1][0][0] > .55*min(word[4],bands[-1][0][4]):
            bands.append([])
        bands[-1].append(word)
    lines = []
    for band in bands:
        ordered=sorted(band,key=lambda w:w[1])
        lines.append((median(w[0] for w in band),ordered[0][1],max(w[2] for w in band),
                      ' '.join(w[3] for w in ordered),median(w[4] for w in band)))
    return lines


def printed_rows(pages, total, currency, items=None):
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
    rows = _from_lines(lines, total, currency, items)
    if rows:
        return rows
    # Simple word rows need independent structured names and a printed footer.
    words = getattr(pages[0], 'words', None) or []
    if not words or len(words) > 5000:
        return []
    rebuilt = _word_lines(words, slope)
    if not rebuilt or not (items or any(QTY.fullmatch(t) or re.search(r'\bDenumire\b',t,re.I)
                              for _,_,_,t,_ in rebuilt)):
        return []
    return _from_lines(rebuilt, total, currency, items)


INLINE = re.compile(
    r"^(.+?)\s+(\d{1,5}(?:[.,]\d{1,3})?)\s*(?:BUC\.?|KG|L|PCS|EA|LB|G)?"
    r"\s*[x×*@]\s*(\d{1,7}[.,]\d{2})$", re.I)
FOOTER = re.compile(r'^(?:SUB\s*TOTAL|TOTAL|TVA|GRAND TOTAL|AMOUNT DUE|SUMME|TOTALE)\b', re.I)
NON_PRODUCT = re.compile(
    r'\b(?:discount|reducere|coupon|voucher|cash|card|subtotal|tax|vat|tva|total|change|rest)\b'
    r'|[+-]$|\d[.,]\d{2}\s+[A-F]?\s*\S|\d\s*[x×*@]\s*$', re.I)


def _mixed_rows(lines, cutoff, total, currency, items):
    """Read each horizontal band once. Try both printing orders for quantity details.
    Only accept a unique explanation of all rows, with independent name evidence.
    """
    if not items or len(lines) > 2000:
        return []
    bands = []
    for line in lines:
        y, x, end, text, h = line
        if not text.strip(' ._-'):
            continue
        if not bands or y-bands[-1][0][0] > .5*min(h, bands[-1][0][4]):
            bands.append([])
        bands[-1].append(line)

    records = []
    for band in bands:
        ordered = sorted(band, key=lambda a:a[1])
        text = ' '.join(a[3] for a in ordered)
        if FOOTER.match(text):
            break
        if any(a[2] > b[1]+.2*min(a[4],b[4]) for a,b in zip(ordered,ordered[1:])):
            return []
        y, _, _, _, h = ordered[0]
        qty = QTY.fullmatch(text)
        if qty and not qty[3]:
            records.append(('detail',y,h,(number(qty[1]),number(qty[2]))))
            continue
        match = PRICE.search(text)
        if not match or ordered[-1][2] < cutoff:
            if records:
                return []
            continue
        name = text[:match.start()].strip()
        amount = number(match[1])
        detail = None
        before, after = QTY.fullmatch(name), INLINE.fullmatch(name)
        if before and before[3]:
            detail = number(before[1]),number(before[2])
            name = before[3]
        elif after:
            detail = number(after[2]),number(after[3])
            name = after[1]
        if (amount <= 0 or not any(c.isalpha() for c in name) or NON_PRODUCT.search(name)
                or ordered[0][1] >= cutoff):
            return []
        records.append(('item',y,h,(name,amount,detail)))
    else:
        return []

    def read(direction):
        by_item = {}
        for idx,(kind,y,h,values) in enumerate(records):
            if kind != 'detail':
                continue
            j = idx+direction
            if not 0 <= j < len(records):
                return []
            other,cy,ch,_ = records[j]
            if other != 'item' or abs(y-cy)>2.6*max(h,ch):
                return []
            by_item[j] = values
        rows = []
        for idx,(kind,_,_,values) in enumerate(records):
            if kind != 'item':
                continue
            name,price,inline = values
            if inline and idx in by_item:
                return []
            qty,unit = inline or by_item.get(idx,(number(1),price))
            if qty<=0 or unit<=0 or cents(qty*unit)!=cents(price):
                return []
            rows.append(dict(name=name[:255],quantity=float(qty),unit_price=float(unit),
                             total_price=float(price),currency=currency))
        # Bare line totals are insufficient evidence to erase real quantities.
        if (not by_item and not any(v[2] for kind,_,_,v in records if kind=='item')
                and any(number(i['quantity']) != 1 for i in items)):
            return []
        if len(rows)<2 or not consistent(rows,total) or not _supported_names(rows,items):
            return []
        return rows

    preceding, following = read(1), read(-1)
    if preceding and following and preceding != following:
        return []
    return preceding or following


def _from_lines(lines, total, currency, items):
    left = min(row[1] for row in lines)
    right = max(row[2] for row in lines)
    cutoff = left + .68*(right-left)
    menu = _menu_rows(lines, cutoff, total, currency)
    if menu is not None:
        return menu
    if items:
        mixed = _mixed_rows(lines, cutoff, total, currency, items)
        if mixed:
            return mixed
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
                if re.search(r'\d[.,]\d{2}\s+[A-F]?\s*\S',content,re.I):
                    return []
                names.append((content, y, height))
    if not groups:
        return _plain_rows(lines, cutoff, total, currency, items)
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


def has_discount(structure):
    """Report only explicit OCR discounts, never a balancing difference."""
    return any(entry.get('type') in ('line_discount', 'basket_discount')
               and (entry.get('amount') or 0) < 0
               for group in ('applied_adjustments', 'basket_adjustments', 'unresolved_adjustments')
               for entry in structure.get(group, []))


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
        unit_price = float(number(unit))
        if 'discount' in row or row.get('kind', 'item') not in ('item', 'discount'):
            raise ValueError('Update Core and use Add discount on the receipt.')
        if row.get('kind') == 'discount':
            if number(qty) != 1:
                raise ValueError('Enter one amount for the receipt discount.')
            cost, unit_price = -cost, -unit_price
        items.append(dict(name=name.strip(), quantity=float(number(qty)),
                          unit_price=unit_price, total_price=cost/100,
                          currency=currency))
    if not consistent(items, total):
        raise ValueError('Items must match the receipt total.')
    return items


def conflicting_rows(pages, items, structure):
    """Catch balanced but merged rows without inventing products or prices."""
    if not pages or len(pages)!=1 or not items or any(structure.get(k) for k in (
            'basket_adjustments','applied_adjustments','unresolved_adjustments')):
        return False
    if any(re.search(r'\d[.,]\d{2}\s+[A-F]\s+[^\d\s]',i['name']) for i in items):
        return True
    # Compare independently printed quantity extensions as a multiset.
    # Require several explicit details, so isolated packaging text is ignored.
    details = []
    for line in getattr(pages[0],'lines',None) or []:
        text = ' '.join((line.content or '').split())
        if FOOTER.match(text):
            break
        match = QTY.fullmatch(text)
        if match and not match[3]:
            details.append(cents(number(match[1])*number(match[2])))
    if len(details)<3:
        return False
    actual = Counter(cents(i['total_price']) for i in items)
    return bool(Counter(details)-actual)
