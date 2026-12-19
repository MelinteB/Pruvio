"""Transcribed amounts only. No photo or personal fiscal identifiers."""
from types import SimpleNamespace
import unittest
from app.services.receipt_recovery import printed_rows, reviewed_rows, consistent, cents, verified_replacement

AMOUNTS = [101,18,2699,699,799,799,799,599,1099,1299,399,1999,799,1299,1299,1999,
           1349,899,849,999,999,999,499,499,1124,1499,709,749,699,2850,300,101,18]


def page():
    lines = []
    def add(text, x, y, width):
        lines.append(SimpleNamespace(content=text, polygon=[x,y,x+width,y,x+width,y+8,x,y+8]))
    for i, value in enumerate(AMOUNTS):
        qty = 6 if i in (29,30) else 1
        add(f'{qty},000 BUC x {value/qty/100:.2f}', 12, 24*i, 110)
        add({29:'Apa',30:'Garantie 1 buc'}.get(i, 'Produs'), 0, 24*i+12, 95)
        add(f'{value/100:.2f} A', 200, 24*i+11, 40)
    add('SUBTOTAL', 0, 24*33, 75)
    add('318.46', 200, 24*33, 40)
    return SimpleNamespace(lines=lines)


class Recovery(unittest.TestCase):
    def test_lidl(self):
        rows = printed_rows([page()],318.46,'RON')
        self.assertEqual(len(rows),33)
        self.assertEqual([cents(r['total_price']) for r in rows],AMOUNTS)
        self.assertEqual(rows[4],rows[5])
        self.assertEqual((rows[29]['quantity'],rows[29]['unit_price']),(6,4.75))
        self.assertEqual((rows[30]['quantity'],rows[30]['unit_price']),(6,.5))
        self.assertEqual(reviewed_rows(rows,318.46,'RON'),rows)

    def test_no_guessing(self):
        for index in (1,5,8,90):
            p = page()
            p.lines.pop(index)
            self.assertFalse(printed_rows([p],318.46,'RON'))
        p = page()
        p.lines[90].content = '1.000 BUC x 0.50'
        self.assertFalse(printed_rows([p],318.46,'RON'))
        self.assertFalse(printed_rows([page()],318.45,'RON'))

    def test_manual(self):
        item = dict(name='Apa',quantity='6',unit_price='4,75',total_price=900)
        self.assertEqual(reviewed_rows([item],28.5,'RON')[0]['total_price'],28.50)
        self.assertFalse(consistent([dict(item,total_price=4.75)],4.75))
        for value in ('0','-4','NaN','inf','4.741','4.74','1e9'):
            with self.assertRaises(ValueError):
                reviewed_rows([dict(item,unit_price=value)],28.5,'RON')
        self.assertEqual(reviewed_rows([dict(item,quantity='0.125',unit_price='1')],.13,'RON')[0]['total_price'],.13)

    def test_combined_lines(self):
        p = page()
        p.lines[87].content = '6 BUC × 4,75   Apa   minerala  28,50 A'
        p.lines[87].polygon[2:6:2] = [240,240]
        del p.lines[88:90]
        self.assertEqual(printed_rows([p],318.46,'RON')[29]['name'], 'Apa minerala')
        for bad in ('6 x 4,75 Apa 28,49', '6 x 4,75 Apa - 28,50', '6 x 4,75 28,50'):
            p.lines[87].content = bad
            self.assertFalse(printed_rows([p],318.46,'RON'))

    def test_easy_entry(self):
        for price, expected in [('12',12),(' 12, ',12),('12.',12),(',5',.5),('1 250,5',1250.5)]:
            row = dict(name='  Apa   plata ',quantity=' 1 ',unit_price=price)
            self.assertEqual(reviewed_rows([row],expected,'RON')[0]['name'],'Apa plata')
        for bad in ('1 2','12..','12.000','1.2.','12,3,'):
            with self.assertRaises(ValueError):
                reviewed_rows([dict(row,unit_price=bad)],12,'RON')

    def test_tilted_columns_do_not_cross_headers(self):
        for slope in (-.11, .11):
            p = page()
            for line in p.lines:
                poly = line.polygon
                for i in range(1,8,2):
                    poly[i] += slope*poly[i-1]
            rows = printed_rows([p],318.46,'RON')
            self.assertEqual([cents(r['total_price']) for r in rows], AMOUNTS)
            self.assertEqual([r['name'] for r in rows[29:31]], ['Apa','Garantie 1 buc'])

    def test_price_outside_name_band_requires_review(self):
        p = page()
        poly = p.lines[2].polygon
        for i in range(1,8,2):
            poly[i] += 10
        self.assertFalse(printed_rows([p],318.46,'RON'))

    def test_balanced_swapped_prices(self):
        p = page()
        correct = printed_rows([p],318.46,'RON')
        wrong = [dict(i) for i in correct]
        wrong[29]['name'],wrong[30]['name'] = wrong[30]['name'],wrong[29]['name']
        self.assertTrue(consistent(wrong,318.46))
        self.assertEqual(verified_replacement([p],318.46,'RON',wrong,{}),correct)
        self.assertFalse(verified_replacement([p],318.46,'RON',correct,{}))
        self.assertFalse(verified_replacement([p],318.46,'RON',wrong,{'applied_adjustments':[1]}))

    def test_merged_descriptions(self):
        p = page()
        correct = printed_rows([p],318.46,'RON')
        wrong = [dict(i) for i in correct]
        wrong[29]['name'] += '\n'+wrong.pop(30)['name']
        wrong[29].update(quantity=1, unit_price=31.50, total_price=31.50)
        self.assertTrue(consistent(wrong,318.46))
        self.assertEqual(verified_replacement([p],318.46,'RON',wrong,{}),correct)

    def test_simple_columns(self):
        def line(s,x,y,w):
            return SimpleNamespace(content=s,polygon=[x,y,x+w,y,x+w,y+8,x,y+8])
        p=SimpleNamespace(lines=[line('Paine',0,10,75),line('4,50 A',160,11,40),
                                 line('Lapte',0,22,80),line('8,90 B',160,21,40),
                                 line('TOTAL 13,40',0,40,200)])
        items=[dict(name='Paine Lapte',quantity=1,unit_price=13.40,total_price=13.40)]
        def recover():
            return verified_replacement([p],13.40,'RON',items,{})
        self.assertEqual([(i['name'],i['total_price']) for i in recover()],[('Paine',4.5),('Lapte',8.9)])
        p.lines.insert(0,line('Ambiguous',0,10,75))
        self.assertFalse(recover())
        p.lines.pop(0)
        p.lines.pop(1)
        self.assertFalse(recover())
