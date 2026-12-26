"""Independent checks for tills printing a quantity line above each name.
Only for review. No database changes, digit substitution or balancing entries.
"""
import re
from statistics import median
from .receipt_recovery import QTY, FOOTER, NON_PRODUCT, _word_lines, cents, number, reviewed_rows

AMOUNT = re.compile(r'([-−]?)(\d{1,7}[.,]\d{2})([-−]?)[A-F]?', re.I)
DISCOUNT = re.compile(r'^(?:DISCOUNT|REDUCERE|CUPON|VOUCHER)\b',re.I)


def photo_band(pages):
    """Horizontal extent of all OCR words. Keep the full height and a margin."""
    if len(pages or [])!=1:
        return None
    page=pages[0]
    width=getattr(page,'width',0)
    words=getattr(page,'words',None) or []
    if not width or len(words)<40 or getattr(page,'unit',None)!='pixel':
        return None
    xs=[x/width for w in words for x in (getattr(w,'polygon',None) or [])[::2]]
    if not xs:
        return None
    left,right=max(0,min(xs)-.05),min(1,max(xs)+.05)
    if .16 <= right-left <= .85 and getattr(page,'height',0)>width:
        return left,right
    return None


def columns(pages,target):
    if len(pages or [])!=1 or not target:
        return None
    words=getattr(pages[0],'words',None) or []
    if not 25<=len(words)<=5000:
        return None
    polygons=[getattr(w,'polygon',None) for w in words]
    if any(not p or len(p)!=8 for p in polygons):
        return None
    # Sort each column separately. A leaning price must never become part
    # of the preceding product name or the following quantity.
    xs=sorted(sum(p[::2])/4 for p in polygons)
    split=.30*xs[len(xs)//20]+.70*xs[-1-len(xs)//20]
    slopes=[(p[3]-p[1])/(p[2]-p[0]) for p in polygons if p[2]-p[0]>3*abs(p[7]-p[1])]
    slope=median(slopes) if slopes else 0
    if abs(slope)>.30:
        return None
    left,right=[],[]
    for w,p in zip(words,polygons):
        (left if sum(p[::2])/4<split else right).append(w)
    labels=[]
    qty=None
    for y,_,_,text,h in _word_lines(left,slope):
        if FOOTER.match(text):
            footer_y=y if re.match(r'^TOTAL\b',text,re.I) else None
            break
        match=QTY.fullmatch(text)
        if match and not match[3] and not qty:
            qty=(match[1],match[2],y,h)
        elif DISCOUNT.match(text) and labels and not qty:
            labels.append((text,'1',None,y))
        elif qty:
            q,unit,top,height=qty
            if (not .4*min(height,h)<y-top<2.5*max(height,h) or NON_PRODUCT.search(text)
                    or not any(c.isalpha() for c in text) or match):
                return None
            labels.append((text,q,unit,y))
            qty=None
        elif labels:
            return None
    else:
        return None
    if qty or not 4<=len(labels)<=300:
        return None
    pitch=median(b[3]-a[3] for a,b in zip(labels,labels[1:]))
    prices=[]
    for y,_,_,text,_ in _word_lines(right,slope):
        if labels[0][3]-.7*pitch < y < labels[-1][3]+.7*pitch:
            m=AMOUNT.fullmatch(''.join(text.split()))
            if not m or (m[1] and m[3]):
                return None
            prices.append((y,(-1 if m[1] or m[3] else 1)*cents(m[2])))
    # A weighed item may have a second, unpriced weight breakdown below
    # its gross amount. Require the same description, the same extension,
    # and no second price. Never collapse independently priced repeats.
    if len(labels)>len(prices):
        reduced=[]
        for name,q,unit,y in labels:
            if reduced and unit and number(q)%1 and number(q)>0:
                prev,pq,pu,py=reduced[-1]
                plain=re.sub(r'^\d+[- ]+', '', name.casefold()).removesuffix(' kg').strip()
                if (pu and number(pq)==1 and plain==prev.casefold().strip()
                        and cents(number(q)*number(unit))==cents(pu)
                        and not any(abs(ry-y)<.7*pitch for ry,_ in prices)):
                    reduced[-1]=(prev,q,unit,py)
                    continue
            reduced.append((name,q,unit,y))
        labels=reduced
    # A one-line discount can put the printed TOTAL within the last item's
    # search band. Ignore just one extra, aligned, independently matched total.
    if (footer_y is not None and len(prices)==len(labels)+1 and prices[-1][1]==cents(target)
            and abs(prices[-1][0]-footer_y)<.2*pitch
            and footer_y-labels[-1][3]>.35*pitch
            and abs(prices[-2][0]-labels[-1][3])<.2*pitch):
        prices.pop()
    if len(prices)!=len(labels) or sum(p for _,p in prices)!=cents(target):
        return None
    offsets=[p[0]-r[3] for p,r in zip(prices,labels)]
    if any(abs(d)>.68*pitch for d in offsets) or any(abs(a-b)>.34*pitch for a,b in zip(offsets,offsets[1:])):
        return None
    rows=[]
    for (name,q,unit,_),(_,price) in zip(labels,prices):
        if (unit is None)!=(price<0) or not price:
            return None
        rows.append(dict(name=name,quantity=q,unit_price=unit or f'{-price/100:.2f}',
                         kind='discount' if price<0 else 'item',printed=price))
    return rows


def checked_rows(evidence,total,currency):
    if not evidence:
        return None
    try:
        if any(cents(number(r['quantity'])*number(r['unit_price']))!=abs(r['printed']) for r in evidence):
            return None
        return reviewed_rows(evidence,total,currency)
    except (ValueError,TypeError,ArithmeticError,KeyError):
        return None
