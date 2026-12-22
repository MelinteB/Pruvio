"""Offline regression checks for expense calculation, export and retry behavior."""
from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, patch
from tempfile import TemporaryDirectory
from pathlib import Path

from PIL import Image
from pypdf import PdfReader

from app.react_app import expense_pdf, expenses


def sample():
    return dict(title='Supplier visit', employee='Maria Popescu',
                company={'name':'Exemplu SRL'}, details={'purpose':'Travel & training'},
                totals={'RON':'10.80'}, employee_paid={'RON':'10.80'},
                reimbursement={'RON':'-9.20'},
                items=[dict(case_id=9,document_id=4,merchant='Călătorie <RO>',kind='receipt',
                            expense_date='2026-12-10',paid_by='employee',currency='RON',
                            claimed_amount='10.80',vat_amount='0.80',category='parking')])


class ExpenseWorkflow(TestCase):
    def test_round_each_claim_and_keep_manual_status(self):
        rows=[{'currency':'EUR','claimed_amount':'0.01'} for _ in range(2)]
        body={'items':rows,'report_currency':'RON','fx_settings':{'overrides':{'EUR':'4.50'}}}
        preview=expenses.preview_report(body,identity=None)
        self.assertEqual(preview['total'],'0.10')
        self.assertTrue(preview['quotes']['EUR']['manual'])
        self.assertNotIn('converted_amount',rows[0])
        total,*_=expenses.convert_rows(rows,'RON',body)
        self.assertEqual(total,Decimal('0.10'))
        self.assertEqual(rows[1]['converted_amount'],'0.05')

    def test_mixed_uses_one_published_table(self):
        rates=('2026-12-15',{'RON':Decimal(1),'EUR':Decimal('5.1')})
        with patch('app.services.reference_fx.bnr_rates',return_value=rates) as fetch:
            result=expenses.preview_report(dict(items=[dict(currency=c,claimed_amount='1.00')
                for c in ('EUR','EUR','USD','RON')],fx_settings={'overrides':{'USD':'4.25'}}))
            fetch.assert_called_once()
            self.assertEqual(result['total'],'15.45')
            self.assertFalse(result['quotes']['EUR']['manual'])
            self.assertEqual(result['quotes']['EUR']['date'],rates[0])

    def test_invalid_claims_and_overrides(self):
        for value in ('0','-1','1.111','NaN','Infinity','1000000001'):
            with self.assertRaises(ValueError):
                expenses.preview_report({'items':[dict(currency='RON',claimed_amount=value)]})
        for overrides in ({'EUR':' '},{'EUR':'0'},{'USD':'4'}):
            with self.assertRaises(ValueError):
                expenses.preview_report({'items':[dict(currency='EUR',claimed_amount='1')],
                                         'fx_settings':{'overrides':overrides}})

    def test_retry_returns_saved_id_before_billing(self):
        db=MagicMock()
        db.query.return_value.filter_by.return_value.first.return_value=SimpleNamespace(id=8)
        with patch.object(expenses,'prior_report',return_value=SimpleNamespace(id=11)) as find:
            result=expenses.create_report(None,{'request_id':'a'*32,'company_id':8},[SimpleNamespace(id=3)],db)
            self.assertEqual(result,{'id':11})
            find.assert_called_once_with(db,3,8,'a'*32)
            db.add.assert_not_called()

    def test_summary_handles_long_notes_and_amount_to_return(self):
        data=sample()
        data['items'][0]['notes']='a'*500
        data['items'][0]['business_reason']='b'*500
        pdf=PdfReader(expense_pdf.summary_pdf(25,data,datetime(2026,12,16),None))
        content=' '.join(page.extract_text() for page in pdf.pages)
        for word in ('Călătorie <RO>','Return to company','9.20','20.00','Summary only','Approved by'):
            self.assertIn(word,content)

    def test_source_privacy(self):
        db=MagicMock()
        db.query.return_value.filter.return_value.__iter__.return_value=[]
        with patch.object(expense_pdf,'resolve_document_path') as resolve:
            pdf=PdfReader(expense_pdf.render_expense_pdf(db,7,25,sample(),datetime(2026,12,16)))
            resolve.assert_not_called()
            self.assertIn('another account',' '.join(page.extract_text() for page in pdf.pages))

    def test_owned_scan_and_damaged_file(self):
        db=MagicMock()
        db.query.return_value.filter.return_value.__iter__.return_value=[SimpleNamespace(id=9)]
        with TemporaryDirectory() as folder:
            scan=Path(folder)/'scan.png'
            Image.new('RGB',(200,500),'white').save(scan)
            with patch.object(expense_pdf,'resolve_document_path',return_value=scan):
                pdf=PdfReader(expense_pdf.render_expense_pdf(db,7,25,sample(),datetime(2026,12,16)))
                self.assertEqual(len(pdf.pages),3)
                self.assertIn('Expense 1',pdf.outline[0].title)
                scan.write_bytes(b'broken')
                with self.assertRaisesRegex(ValueError,'Cannot attach scan #1'):
                    expense_pdf.render_expense_pdf(db,7,25,sample(),datetime(2026,12,16))

    def test_romanian_picture_logo_and_local_numbers(self):
        import base64
        from io import BytesIO
        db=MagicMock()
        db.query.return_value.filter.return_value.__iter__.return_value=[SimpleNamespace(id=9)]
        data=sample()
        buf=BytesIO()
        Image.new('RGB',(75,30),'green').save(buf,format='PNG')
        data['company']['logo_data']='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()
        with TemporaryDirectory() as folder:
            scan=Path(folder)/'scan.png'
            Image.new('RGB',(200,240),'white').save(scan)
            with patch.object(expense_pdf,'resolve_document_path',return_value=scan):
                pdf=PdfReader(expense_pdf.render_expense_pdf(db,7,25,data,datetime(2026,12,16),'ro'))
                text=' '.join(page.extract_text() for page in pdf.pages)
                for label in ('DECONT DE CHELTUIELI','De restituit firmei','9,20','10.12.2026','Cheltuială #1','Anexă 1','Aprobat de'):
                    self.assertIn(label,text)
                self.assertNotIn('Expense report',text)
                self.assertGreaterEqual(len(pdf.pages[0].images),2)
                self.assertEqual(len(pdf.pages[-1].images),1)

    def test_device_copy_notice_only_for_local_assembly(self):
        for lang,phrase in [('ro','nu se păstrează în cloud'),('en','do not store receipt photos')]:
            pdf=PdfReader(expense_pdf.summary_pdf(25,sample(),datetime(2026,12,16),None,lang,local=True))
            text=' '.join(' '.join(p.extract_text() for p in pdf.pages).split())
            self.assertIn(phrase,text)
            self.assertNotIn('Summary only',text)
            self.assertNotIn('Rezumat',text)
