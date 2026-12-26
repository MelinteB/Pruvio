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


def restaurant():
    lines=[]
    def add(text,x,y,w):
        lines.append(SimpleNamespace(content=text,polygon=[x,y-8,x+w,y-8,x+w,y+8,x,y+8]))
    add('Denumire',230,415,86)
    add('Cant. x Pret',515,418,118)
    for i,(name,price) in enumerate(zip(
            ['Burrata','Fanta 0.25','Limonda de casa','Mediteraneana','Cotto e funghi'],
            ['1,0 x 52,0 B','1,0 x 15,0 A','2,0 x 25,0 A','1,0 x 40,0 B','1,0 x 58,0 B'])):
        add(name,230-3*i,456+42*i,155)
        add(price,578,479+42*i,115)
    add('Total 215.00 RON',205,700,438)
    add('TVA A 21.00% 11.28 RON',205,750,450)
    add('10% (21.50 RON) 236.50 RON',260,895,360)
    return SimpleNamespace(lines=lines)


class ReceiptLayouts(unittest.TestCase):
    def test_name_then_quantity_and_unit_price(self):
        rows=printed_rows([restaurant()],215,'RON')
        self.assertEqual([(i['name'],i['quantity'],i['unit_price'],i['total_price']) for i in rows],
            [('Burrata',1,52,52),('Fanta 0.25',1,15,15),('Limonda de casa',2,25,50),
             ('Mediteraneana',1,40,40),('Cotto e funghi',1,58,58)])
        wrong=[dict(i) for i in rows]
        wrong[0]['name']+=' '+wrong.pop(1)['name']
        wrong[0].update(unit_price=67,total_price=67)
        self.assertEqual(verified_replacement([restaurant()],215,'RON',wrong,{}),rows)

    def test_no_shifting_after_missing_row(self):
        for i in (2,3,6,9,12):
            p=restaurant()
            p.lines.pop(i)
            self.assertFalse(printed_rows([p],215,'RON'))
        self.assertFalse(printed_rows([restaurant()],236.50,'RON'))

    def test_lidl_real_names_and_repeats(self):
        p=page()
        for idx,name in {4:'Servetele umede diverse',5:'Servetele umede diverse',
                         13:'Paste umplute premium',14:'Paste umplute premium',
                         28:'Mix salata Prestigio',29:'Aqua Carpatica',
                         30:'Garantie 1 buc',31:'Sacosa maiou',32:'Ecotaxa/Cost DEEE'}.items():
            p.lines[idx*3+1].content=name
        rows=printed_rows([p],318.46,'RON')
        self.assertEqual(len(rows),33)
        self.assertEqual(rows[13],rows[14])
        self.assertEqual([(i['name'],i['total_price']) for i in rows[28:]],
            [('Mix salata Prestigio',6.99),('Aqua Carpatica',28.50),
             ('Garantie 1 buc',3),('Sacosa maiou',1.01),('Ecotaxa/Cost DEEE',.18)])

    def test_merged_ocr_lines_with_independent_words(self):
        for p,total,count in [(restaurant(),215,5),(page(),318.46,33)]:
            p.words=[]
            for line in p.lines:
                x,y,right,_,_,bottom,*_=line.polygon
                tokens=line.content.split()
                for idx,token in enumerate(tokens):
                    start=x+(right-x)*idx/len(tokens)
                    end=x+(right-x)*(idx+1)/len(tokens)
                    p.words.append(SimpleNamespace(content=token,polygon=[
                        start,y,end,y,end,bottom,start,bottom]))
            p.lines[2].content+=' '+p.lines[3].content+' '+p.lines[4].content
            del p.lines[3:5]
            self.assertEqual(len(printed_rows([p],total,'RON')),count)
            self.assertFalse(printed_rows([p],total+1,'RON'))

    def test_bad_digit_is_not_corrected_by_guessing(self):
        p=restaurant()
        p.lines[3].content='1,0 x 62,0 B'
        self.assertFalse(printed_rows([p],215,'RON'))


class DiscountReview(unittest.TestCase):
    def test_receipt_only(self):
        item = dict(name='Milk', quantity='3', unit_price='5')
        discount = dict(kind='discount', name='Voucher', quantity='1', unit_price='2,50')
        rows = reviewed_rows([item, discount], 12.50, 'RON')
        self.assertEqual(rows[0], reviewed_rows([item], 15, 'RON')[0])
        self.assertEqual(rows[1]['total_price'], -2.50)
        for invalid in [[item, discount, discount], [dict(item, discount='2.50')],
                        [item, dict(discount, quantity='2', unit_price='1.25')]]:
            with self.assertRaises(ValueError):
                reviewed_rows(invalid, 12.50, 'RON')

    def test_explicit_evidence_only(self):
        from app.services.receipt_recovery import has_discount
        for key in ('applied_adjustments', 'unresolved_adjustments', 'basket_adjustments'):
            for kind in ('line_discount', 'basket_discount', 'basket_reconciliation', 'surcharge', 'unknown_adjustment'):
                self.assertEqual(has_discount({key: [dict(type=kind, amount=-2)]}),
                                 kind in ('line_discount', 'basket_discount'))


class AcrossLayouts(unittest.TestCase):
    def make_page(self, texts):
        lines=[]
        for i,text in enumerate(texts):
            y=i*14
            lines.append(SimpleNamespace(content=text,polygon=[0,y,220,y,220,y+10,0,y+10]))
        return SimpleNamespace(lines=lines)

    def merged(self, names, amount):
        return [dict(name=names,quantity=1,unit_price=amount,total_price=amount)]

    def test_weight_and_repeats(self):
        p=self.make_page(['Bread 7.49 B','0,182 KG x 94,90','Fish 17,27 B',
                          'Plant 14,99 B','Plant 14,99 B','Plant 14,99 B',
                          'SUBTOTAL 69.73','CARD 69.73'])
        items=self.merged('Bread Fish Plant Plant Plant',69.73)
        rows=verified_replacement([p],69.73,'RON',items,{})
        self.assertEqual([r['name'] for r in rows],['Bread','Fish','Plant','Plant','Plant'])
        self.assertEqual((rows[1]['quantity'],rows[1]['unit_price'],rows[1]['total_price']),(.182,94.9,17.27))
        p.lines[2].content='Fish 17.28 B'
        self.assertFalse(verified_replacement([p],69.73,'RON',items,{}))

    def test_following_quantity(self):
        p=self.make_page(['Soup 12.00','2 EA @ 6.00','Tea 3.00','TOTAL 15.00'])
        rows=verified_replacement([p],15,'USD',self.merged('Soup Tea',15),{})
        self.assertEqual([(i['quantity'],i['unit_price']) for i in rows],[(2,6),(1,3)])

    def test_inline_and_plain(self):
        p=self.make_page(['Water 2 × 1,25 2,50','Rice 5,00','TOTAL 7,50'])
        rows=verified_replacement([p],7.5,'EUR',self.merged('Water Rice',7.5),{})
        self.assertEqual([r['total_price'] for r in rows],[2.5,5])
        self.assertFalse(verified_replacement([p],7.5,'EUR',self.merged('Water Sugar',7.5),{}))

    def test_merged_plain_lines_from_words(self):
        p=self.make_page(['Milk Eggs 4.00 3.00','Total 7.00'])
        p.words=self.make_page(['Milk 4.00','Eggs 3.00','Total 7.00']).lines
        items=self.merged('Milk Eggs',7)
        self.assertEqual([r['name'] for r in verified_replacement([p],7,'USD',items,{})],['Milk','Eggs'])

    def test_conflict_requires_review(self):
        from app.services.receipt_recovery import conflicting_rows
        p=self.make_page(['1x2.00','Juice 2.00','1x2.00','Juice 2.00','2x3.00','Tea 6.00','Total 10.00'])
        self.assertTrue(conflicting_rows([p],self.merged('Juice Juice Tea',10),{}))
        self.assertFalse(conflicting_rows([p],printed_rows([p],10,'USD'),{}))
        self.assertFalse(conflicting_rows([p],self.merged('Juice Juice Tea',10),{'basket_adjustments':[1]}))

    def test_visible_segment_with_first_header_outside_frame(self):
        # The target here is just the sum of the eight transcribed lines.
        names=['Spec. cu ardei umpluti','Meniu Pui High Protein','Paine cu maia integrala',
               'File de macrou afumat','Chef Select Guacamole']+['Craciunita']*3
        amounts=[999,1999,749,1727,849,1499,1499,1499]
        lines=[]
        for i,(name,price) in enumerate(zip(names,amounts)):
            if i:
                lines.append('0,182 KG x 94,90' if i==3 else f'1,000 BUC x {price/100:.2f}')
            lines.append(f'{name} {price/100:.2f} B')
        p=self.make_page(lines+['SUBTOTAL'])
        total=sum(amounts)/100
        items=self.merged(' '.join(names),total)
        rows=verified_replacement([p],total,'RON',items,{})
        self.assertEqual([r['name'] for r in rows],names)
        self.assertEqual([cents(r['total_price']) for r in rows],amounts)
        self.assertFalse(verified_replacement([p],521.17,'RON',items,{}))

    def test_keep_existing_quantity_without_evidence(self):
        p=self.make_page(['Bread 3.00','Water 4.00','Total 7.00'])
        items=self.merged('Bread',3)+[dict(name='Water',quantity=2,unit_price=2,total_price=4)]
        self.assertFalse(verified_replacement([p],7,'USD',items,{}))

class TwoLineColumns(unittest.TestCase):
    # Transcribed segments, with simulated word boxes. Not a complete receipt.
    lines = [('Sacosa malou',101),('Ecotaxa/Cost DEEE',18)]*2 + [
        ('Mozzarella lapte biv',1899),('Budinca Proteica',499),
        ('Budinca Proteica',499),('Calamar in stil mediter',1499),
        ('Budinca Proteica',499),('Specialitati libaneze',899)]

    def sample(self):
        words = []
        def word(text,x,y,w):
            words.append(SimpleNamespace(content=text,polygon=[x,y,x+w,y,x+w,y+8,x,y+8]))
        for i,(name,price) in enumerate(self.lines):
            y=i*24
            value=f'{price/100:.2f}'.replace('.',',')
            for x,t in zip([20,62,92,104],['1,000','BUC','x',value]):
                word(t,x,y,len(t)*5)
            x=0
            for t in name.split():
                word(t,x,y+12,len(t)*5)
                x+=len(t)*5+4
            word(value,202,y+1,28)
            word('B',235,y+1,5)
        word('SUBTOTAL',0,len(self.lines)*24,60)
        items=[dict(name=n,quantity=1,unit_price=self.lines[(i+1)%len(self.lines)][1]/100,
                    total_price=p/100) for i,(n,p) in enumerate(self.lines)]
        return SimpleNamespace(lines=[],words=words),items,sum(p for n,p in self.lines)/100

    def test_right_column_overlaps_quantity(self):
        p,items,total=self.sample()
        rows=verified_replacement([p],total,'RON',items,{})
        self.assertEqual([(r['name'],cents(r['unit_price'])) for r in rows],self.lines)
        self.assertFalse(verified_replacement([p],total+36.56,'RON',items,{}))
        self.assertFalse(verified_replacement([p],total,'RON',items,{'applied_adjustments':[1]}))

    def test_split_names(self):
        p,items,total=self.sample()
        items[0]['name']='Sacosa'
        items[1]['name']='malou Ecotaxa/Cost DEEE'
        self.assertEqual(verified_replacement([p],total,'RON',items,{})[0]['name'],'Sacosa malou')

    def test_missing_or_changed_price_never_moves_neighbors(self):
        for mutation in ('missing','changed','different product'):
            p,items,total=self.sample()
            if mutation=='missing':
                p.words.pop(6)
            elif mutation=='changed':
                p.words[6].content='0,18'
            else:
                items[0]['name']='Other'
            self.assertFalse(verified_replacement([p],total,'RON',items,{}))
