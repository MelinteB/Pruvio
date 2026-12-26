"""No customer image, barcode or merchant identifiers. Simulated OCR geometry."""
from types import SimpleNamespace
import unittest
from app.services.receipt_checks import columns, checked_rows, photo_band
from app.services.receipt_recovery import cents
from app.services.receipt_vision import Line, Reading, reconcile, supported_corrections

PRICES=[101,18,101,18,1479,899,1999,1999,1999,4999,1949,1949,1949,5999,1899,499,499,1499,499,899,899,1537,1349,1299,1999,1149,499,699,861,-246,999,1999,749,1727,849,1499,1499,1499]


def sample():
    words=[]
    def add(text,x,y,w):
        words.append(SimpleNamespace(content=text,polygon=[x,y,x+w,y,x+w,y+8,x,y+8]))
    names={0:'Sacosa',1:'Ecotaxa',2:'Sacosa',3:'Ecotaxa',14:'Mozzarella',
           15:'Budinca',16:'Budinca',17:'Calamar',18:'Budinca',28:'Banane',29:'DISCOUNT'}
    for i,price in enumerate(PRICES):
        y=100+26*i+(22 if i>28 else 0)
        if price>0:
            qty,unit,cost={21:('0,162','KG','94,90'),33:('0,182','KG','94,90')}.get(
                i,('1,000','BUC',f'{price/100:.2f}'))
            for x,t in zip((22,59,86,99),(qty,unit,'x',cost)):
                add(t,x,y,len(t)*5)
        add(names.get(i,'Produs'),0,y+12,49)
        if i==28:
            add('1,232 KG x 6,99',22,y+23,101)
            add('1001-Banane kg',0,y+34,99)
        add(f'{abs(price)/100:.2f}'+('-B' if price<0 else ' B'),200,y+1+i*.25,39)
    add('SUBTOTAL',0,y+36,59)
    add('521,17',200,y+36,39)
    return [SimpleNamespace(width=650,height=1400,unit='pixel',words=words)]


class ReceiptChecks(unittest.TestCase):
    def test_long_receipt(self):
        pages=sample()
        evidence=columns(pages,521.17)
        rows=checked_rows(evidence,521.17,'RON')
        self.assertTrue(rows)
        self.assertEqual([cents(r['total_price']) for r in rows],PRICES)
        self.assertEqual([rows[i]['quantity'] for i in [21,28,33]],[.162,1.232,.182])
        self.assertEqual(sum(r['name']=='Budinca' for r in rows),3)
        self.assertEqual(rows[29]['total_price'],-2.46)
        self.assertTrue(photo_band(pages))

    def test_never_balance_missing_or_unsigned_rows(self):
        for price in ['2.46 B','2.47-B','']:
            pages=sample()
            next(w for w in pages[0].words if w.content=='2.46-B').content=price
            self.assertIsNone(columns(pages,521.17))
        self.assertIsNone(columns(sample(),521.18))

    def test_two_readers_can_recover_omitted_discount(self):
        evidence=columns(sample(),521.17)
        result={'items':[], 'receipt_total':521.17, 'currency':'RON','_receipt_columns':evidence}
        lines=[Line(name=r['name'],quantity=r['quantity'],unit_price=r['unit_price'],
                    total=f"{r['printed']/100:.2f}",discount=False) for r in evidence if r['printed']>0]
        reading=Reading(currency='RON',total='521.17',complete=True,items=lines)
        self.assertEqual([cents(r['total_price']) for r in reconcile(result,reading)],PRICES)
        lines[2].name='Different'
        with self.assertRaises(ValueError):
            reconcile(result,reading)

    def test_misplaced_unit_needs_independent_total(self):
        reading=Reading(currency='RON',total='18.99',complete=True,items=[
            Line(name='Mozzarella',quantity='1',unit_price='4.99',total='18.99',discount=False)])
        result=dict(currency='RON',receipt_total=18.99,items=[])
        self.assertIsNone(reconcile(result,reading))
        result['items']=[dict(name='Mozzarella',quantity=1,unit_price=4.99,total_price=18.99)]
        self.assertEqual(reconcile(result,reading)[0]['unit_price'],18.99)

    def test_partial_match_keeps_azure_order_and_repeats(self):
        rows=[dict(name='Book',quantity=100,unit_price=19.99,total_price=19.99),
              dict(name='Milk',quantity=1,unit_price=3,total_price=3)]
        reading=Reading(currency='RON',total='22.99',complete=True,items=[
            Line(name='Book',quantity='1',unit_price='19.99',total='19.99',discount=False),
            Line(name='Milk',quantity='1',unit_price='4',total='4',discount=False)])
        result=dict(currency='RON',receipt_total=22.99,items=rows)
        proposal=supported_corrections(result,reading)
        self.assertEqual(proposal[0]['quantity'],1)
        self.assertEqual(proposal[1],rows[1])
        self.assertEqual(rows[0]['quantity'],100)
        rows.append(rows[0])
        self.assertIsNone(supported_corrections(result,reading))

class TillGeometry(unittest.TestCase):
    def read(self, total_text='8.00', marker='Xx', last='-1.00'):
        words=[]
        def at(x,y,text):
            w=5*len(text)
            words.append(SimpleNamespace(content=text,polygon=[x,y,x+w,y,x+w,y+10,x,y+10]))
        for i in range(6):
            y=i*30
            for x,value in [(0,'2'),(30,marker),(70,'0.75')]:
                at(x,y,value)
            at(0,y+15,'LAPTE')
            at(300,y+15,'1.50')
        at(0,180,'REDUCERE')
        if last:
            at(300,180,last)
        at(0,195,'TOTAL')
        at(300,195,total_text)
        return checked_rows(columns([SimpleNamespace(words=words)],'8.00'),'8.00','RON')

    def test_close_footer_and_doubled_multiply(self):
        rows=self.read()
        self.assertEqual([cents(r['total_price']) for r in rows],[150]*6+[-100])

    def test_missing_or_conflicting_amount_cannot_balance(self):
        for kwargs in [dict(last=None),dict(last='-2.00'),dict(total_text='9.00'),dict(marker='xxx')]:
            self.assertIsNone(self.read(**kwargs))
