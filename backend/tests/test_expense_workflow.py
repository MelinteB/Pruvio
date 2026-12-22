"""Offline regression checks for expense calculation, export and retry behavior."""
from datetime import datetime, date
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
        with patch('app.services.expense_rates.archive',return_value={date(2026,12,15):rates[1]}) as fetch:
            result=expenses.preview_report(dict(items=[dict(currency=c,claimed_amount='1.00',expense_date='2026-12-15')
                for c in ('EUR','EUR','USD','RON')],fx_settings={'overrides':{'USD':'4.25'}}))
            fetch.assert_called_once()
            self.assertEqual(result['total'],'15.45')
            self.assertFalse(result['quotes']['EUR:2026-12-15']['manual'])
            self.assertEqual(result['quotes']['EUR:2026-12-15']['date'],rates[0])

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
                self.assertEqual(len(pdf.pages),2)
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

class DatedRates(TestCase):
    def setUp(self):
        self.items=[dict(currency='EUR',claimed_amount='10',expense_date=d,date='2026-12-21')
                    for d in ('2026-12-11','2026-12-14','2026-12-13')]
        self.archive={date(2026,12,11):{'EUR':Decimal('5.1'),'RON':Decimal(1)},
                      date(2026,12,14):{'EUR':Decimal('5.2'),'RON':Decimal(1)}}

    def test_expense_day_not_scan_day_or_generation_day(self):
        with patch('app.services.expense_rates.archive',return_value=self.archive) as fetch:
            preview=expenses.preview_report({'items':self.items})
            fetch.assert_called_once_with('bnr',2026)
            total,_,_,published,quotes=expenses.convert_rows(self.items,'RON',{})
        self.assertEqual(preview['total'],'154.00')
        self.assertEqual(str(total),preview['total'])
        self.assertIsNone(published)
        self.assertEqual(len(quotes),3)
        self.assertEqual(self.items[-1]['fx_requested_date'],'2026-12-13')
        self.assertEqual(self.items[-1]['fx_date'],'2026-12-11')
        self.assertEqual([i['fx_date'] for i in self.items],[i['fx_date'] for i in preview['lines']])

    def test_single_rate_date_and_no_mutation(self):
        with patch('app.services.expense_rates.archive',return_value=self.archive):
            preview=expenses.preview_report({'items':self.items,'fx_settings':
                         {'date_mode':'fixed','rate_date':'2026-12-14'}})
        self.assertEqual(preview['total'],'156.00')
        self.assertEqual(len(preview['quotes']),1)
        self.assertEqual(preview['lines'][0]['expense_date'],'2026-12-11')
        self.assertEqual(preview['lines'][0]['fx_date'],'2026-12-14')

    def test_rejects_bad_dates_without_using_latest(self):
        with patch('app.services.expense_rates.archive',return_value=self.archive),patch('app.services.reference_fx.bnr_rates') as latest:
            for value in (None, '', '2026-02-29','2026-12-10','2026-12-22','2999-01-01',42):
                with self.subTest(value=value),self.assertRaises(ValueError):
                    expenses.preview_report({'items':self.items,'fx_settings':{'date_mode':'fixed','rate_date':value}})
            latest.assert_not_called()

    def test_pdf_rate_date(self):
        report=sample()
        report['reference_conversion']=dict(currency='EUR',total='2.16',date_mode='fixed',rate_date='2026-12-13')
        report['items'][0].update(converted_amount='2.16',fx_provider='bnr',fx_date='2026-12-11',fx_rate='0.2')
        pdf=PdfReader(expense_pdf.summary_pdf(25,report,datetime(2026,12,18),None,lang='ro'))
        content=' '.join(page.extract_text() for page in pdf.pages)
        for word in ('Data cursului valutar','13.12.2026','11.12.2026','10.12.2026'):
            self.assertIn(word,content)

class ReceiptLinks(TestCase):
    def test_cloud_link_and_manual_or_unowned_fallback(self):
        from io import BytesIO
        image=BytesIO()
        Image.new('RGB',(90,100),'white').save(image,format='PNG')
        db=MagicMock()
        for owned,manual in [(True,()),(True,(0,)),(False,())]:
            db.query.return_value.filter.return_value.__iter__.return_value=[SimpleNamespace(id=9)] if owned else []
            with patch.object(expense_pdf,'is_cloud',return_value=True),patch.object(expense_pdf,'read_paid',return_value=image.getvalue()) as read:
                pdf=PdfReader(expense_pdf.render_expense_pdf(db,7,25,sample(),datetime(2026,12,16),manual_rows=manual))
                links=[a.get_object() for page in pdf.pages for a in page.get('/Annots',[])]
                if owned and not manual:
                    read.assert_called_once_with(db.query.return_value.filter_by.return_value.first.return_value,user_id=7,case_id=9)
                    self.assertTrue(any('/Dest' in a and a['/Dest'][0].idnum==pdf.pages[-1].indirect_reference.idnum for a in links))
                else:
                    read.assert_not_called()
                    self.assertIn('https://pruvs.io/expenses/25?receipt=1',[a.get('/A',{}).get('/URI') for a in links])

class ReportEditing(TestCase):
    @patch.dict('sys.modules', {'app.react_app.commerce':SimpleNamespace(account_plan=lambda db,uid:'plus')})
    def test_owner_revision_and_metering(self):
        import json
        db=MagicMock()
        identity=[SimpleNamespace(id=9,name='Alex')]
        query=db.query.return_value.filter_by.return_value
        query.first.return_value=None
        with self.assertRaises(expenses.HTTPException) as error:
            expenses.update_report(35,None,{},identity,db)
        self.assertEqual(error.exception.status_code,404)
        db.query.return_value.filter_by.assert_called_once_with(id=35,user_id=9)
        prior=sample()
        prior['request_id']='a'*32
        row=SimpleNamespace(id=35,company_id=8,snapshot_json=json.dumps(prior))
        body=dict(title='Updated',details={'purpose':'Travel'},company_id=8,revision=0,
                  items=[dict(prior['items'][0],source_id=9,claimed_amount='7.50')])
        company=SimpleNamespace(id=8,logo_data=None,**{field:'Example' for field in expenses.COMPANY})
        query.first.side_effect=[row,company,row,company,row]
        query.update.side_effect=[1,0]
        with patch.object(expenses,'source',return_value=dict(prior['items'][0],source_id=9,available_amount='10.80')):
            self.assertEqual(expenses.update_report(35,None,body,identity,db),{'id':35,'revision':1})
            saved=query.update.call_args.args[0]['snapshot_json']
            self.assertTrue(saved.startswith('{"request_id":'))
            self.assertEqual(json.loads(saved)['totals'],{'RON':'7.50'})
            self.assertEqual(json.loads(saved)['original_order'],[9])
            db.add.assert_not_called()
            db.commit.assert_called_once()
            with self.assertRaises(expenses.HTTPException) as conflict:
                expenses.update_report(35,None,body,identity,db)
            self.assertEqual(conflict.exception.status_code,409)
            db.rollback.assert_called_once()
            with self.assertRaises(expenses.HTTPException) as stale:
                expenses.update_report(35,None,dict(body,revision=4),identity,db)
            self.assertEqual(stale.exception.status_code,409)

    def test_fit_receipts_to_a4(self):
        from reportlab.pdfgen import canvas
        db=MagicMock()
        db.query.return_value.filter.return_value.__iter__.return_value=[SimpleNamespace(id=9)]
        with TemporaryDirectory() as folder:
            path=Path(folder)/'long.png'
            Image.new('RGB',(180,1800),'white').save(path)
            pdf=PdfReader(expense_pdf.image_pdf(path))
            self.assertEqual(len(pdf.pages),1)
            self.assertEqual(pdf.pages[0].images[0].image.size,(180,1800))
            path=Path(folder)/'source.pdf'
            c=canvas.Canvas(str(path),pagesize=(800,400))
            c.drawString(10,20,'Original receipt')
            c.showPage()
            c.save()
            with patch.object(expense_pdf,'is_cloud',return_value=False),patch.object(expense_pdf,'resolve_document_path',return_value=path):
                exported=PdfReader(expense_pdf.render_expense_pdf(db,7,25,dict(sample(),revision=1),datetime(2026,12,16)))
            page=exported.pages[-1]
            self.assertIn('Original receipt',page.extract_text())
            self.assertAlmostEqual(float(page.mediabox.width),595.28,places=1)
            self.assertAlmostEqual(float(page.mediabox.height),841.89,places=1)

    def test_edit_requires_paid_account_even_with_credits_or_forged_plan(self):
        db=MagicMock()
        db.query.return_value.filter_by.return_value.first.return_value=SimpleNamespace(id=35)
        identity=[SimpleNamespace(id=9)]
        for plan in ('free',None,'unknown','plus','business','pro'):
            account_plan=MagicMock(return_value=plan)
            with patch.dict('sys.modules',{'app.react_app.commerce':SimpleNamespace(account_plan=account_plan)}), patch.object(expenses,'save_report') as save:
                body={'plan':'pro','credits':999}
                if plan in ('plus','business','pro'):
                    expenses.update_report(35,None,body,identity,db)
                    save.assert_called_once()
                else:
                    with self.assertRaises(expenses.HTTPException) as denied:
                        expenses.update_report(35,None,body,identity,db)
                    self.assertEqual(denied.exception.status_code,403)
                    save.assert_not_called()
                account_plan.assert_called_once_with(db,9)

class BoundedPdfExport(TestCase):
    def test_jpeg_orientation_and_dimensions(self):
        with TemporaryDirectory() as folder:
            original=Path(folder)/'landscape.jpg'
            exif=Image.Exif()
            exif[274]=6
            with Image.new('RGB',(4000,2000),'white') as photo:
                photo.save(original,exif=exif)
            before=original.read_bytes()
            pdf=PdfReader(expense_pdf.image_pdf(original))
            self.assertEqual(len(pdf.pages),1)
            image=pdf.pages[0].images[0]
            self.assertIn('/DCTDecode',str(image.indirect_reference.get_object()['/Filter']))
            w,h=image.image.size
            self.assertTrue(w<=1800 and h<=3000)
            self.assertAlmostEqual(h/w,2,places=2)
            self.assertEqual(original.read_bytes(),before)

    def test_busy_scan_export_leaves_summary_available(self):
        import json
        db=MagicMock()
        db.query.return_value.filter_by.return_value.first.return_value=SimpleNamespace(
            id=7,snapshot_json=json.dumps(sample()),created_at=datetime(2026,12,22))
        identity=[SimpleNamespace(id=1)]
        with expense_pdf._scan_slot:
            with self.assertRaises(expenses.HTTPException) as busy:
                expenses.report_pdf(7,identity,db,lang='ro')
            self.assertEqual(busy.exception.status_code,503)
            self.assertIn('rezumatul',busy.exception.detail)
            self.assertEqual(busy.exception.headers['Retry-After'],'5')
            summary=expenses.report_pdf(7,identity,db,scans=False)
            self.assertEqual(summary.status_code,200)
            summary.background.func()
        with patch.object(expense_pdf,'_assemble',side_effect=ValueError('bad scan')):
            with self.assertRaises(expenses.HTTPException) as failed:
                expenses.report_pdf(7,identity,db)
            self.assertEqual(failed.exception.status_code,422)
        self.assertTrue(expense_pdf._scan_slot.acquire(blocking=False))
        expense_pdf._scan_slot.release()

    def test_http_export_streams_the_complete_pdf_and_closes_it(self):
        import asyncio, json
        from io import BytesIO
        db=MagicMock()
        db.query.return_value.filter_by.return_value.first.return_value=SimpleNamespace(
            id=7,snapshot_json=json.dumps(sample()),created_at=datetime(2026,12,22))
        db.query.return_value.filter.return_value.__iter__.return_value=[SimpleNamespace(id=9)]
        photo=BytesIO()
        Image.effect_noise((1000,1500),40).save(photo,format='JPEG')
        async def consume(response):
            return [chunk async for chunk in response.body_iterator]
        with patch.object(expense_pdf,'is_cloud',return_value=True),patch.object(expense_pdf,'read_paid',return_value=photo.getvalue()):
            response=expenses.report_pdf(7,[SimpleNamespace(id=2)],db,lang='ro')
            chunks=asyncio.run(consume(response))
        self.assertGreater(len(chunks),1)
        self.assertTrue(all(len(c)==128*1024 for c in chunks[:-1]))
        self.assertTrue(response.background.func.__self__.closed)
        data=b''.join(chunks)
        self.assertEqual(len(data),int(response.headers['content-length']))
        self.assertEqual(response.headers['cache-control'],'private, no-store')
        reader=PdfReader(BytesIO(data))
        self.assertEqual(len(reader.pages[-1].images),1)
        self.assertIn('Cheltuială #1',reader.pages[-1].extract_text())
