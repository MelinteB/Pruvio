from base64 import b64encode,b64decode
from io import BytesIO
from types import SimpleNamespace
import pytest
from PIL import Image, ImageDraw
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from pypdf import PdfReader
import importlib, pkgutil, app.models
for module in pkgutil.iter_modules(app.models.__path__):
    importlib.import_module("app.models."+module.name)
from app.db import database
from app.react_app import expenses as ex, expense_pdf, commerce, usage, plan_catalog
from app.react_app.expense_logo import normalize_logo, PREFIX

def sample(format='PNG'):
    im=Image.new('RGBA',(900,220),'white')
    d=ImageDraw.Draw(im)
    d.rounded_rectangle((4,4,210,210),radius=46,fill='#124ddb')
    d.polygon([(34,154),(110,50),(178,154)],fill='#68f0cb')
    d.text((240,55),'ATLAS',fill='#132846',font_size=115)
    raw=BytesIO()
    im.convert('RGB').save(raw,format)
    return 'data:image/'+format.lower()+';base64,'+b64encode(raw.getvalue()).decode()

@pytest.mark.parametrize('format',['PNG','JPEG','WEBP'])
def test_clean_resize(format):
    result=normalize_logo(sample(format))
    assert result.startswith(PREFIX)
    im=Image.open(BytesIO(b64decode(result.split(',')[1])))
    assert im.width<=640 and im.height<=240 and not im.getexif()

@pytest.mark.parametrize('bad',[False,{},'https://example.org','data:image/svg+xml;base64,QQ==',PREFIX+'AAAA',PREFIX+'!'*3000000])
def test_bad_logo(bad):
    with pytest.raises(ValueError):normalize_logo(bad)

def test_migration(monkeypatch):
    eng=create_engine('sqlite://')
    monkeypatch.setattr(database,'engine',eng)
    with eng.begin() as conn:
        conn.execute(text('CREATE TABLE pruvs_expense_companies (name TEXT)'))
        conn.execute(text("INSERT INTO pruvs_expense_companies VALUES ('Legacy')"))
    for _ in range(2):database.ensure_compatibility_schema()
    with eng.connect() as conn:
        assert conn.execute(text('SELECT name,logo_data FROM pruvs_expense_companies')).one()==('Legacy',None)

def test_freeze_and_access(monkeypatch,tmp_path):
    eng=create_engine('sqlite://')
    database.Base.metadata.create_all(eng)
    user=[SimpleNamespace(id=1,name='Ana Pop')]
    other=[SimpleNamespace(id=2)]
    request=SimpleNamespace(headers={})
    reservations=[]
    monkeypatch.setattr(usage,'reserve',lambda *a,**kw: reservations.append(a))
    monkeypatch.setattr(usage,'finish',lambda *a:None)
    monkeypatch.setattr(commerce,'account_plan',lambda *a:'free')
    monkeypatch.setattr(plan_catalog,'plan_catalog',lambda *a:{})
    monkeypatch.setattr(ex,'source',lambda db,uid,kind,num:dict(kind=kind,case_id=num,source_id=num,available_amount='150.00',merchant='Cluj',currency='RON'))
    with Session(eng) as db:
        profile=ex.create_company(dict(name='Atlas',logo_data=sample()),user,db)
        cid=profile['id']
        assert ex.companies(other,db)==[]
        with pytest.raises(HTTPException):ex.update_company(cid,dict(name='New'),other,db)
        assert ex.update_company(cid,dict(name='Atlas SRL'),user,db)['logo_data']==profile['logo_data']
        item=dict(kind='receipt',source_id=1,category='fuel',paid_by='employee',claimed_amount='125.20',vat_amount='12.50',expense_date='2026-12-01',business_reason='Site visit',notes='Client A')
        body=dict(title='Cluj travel',details=dict(purpose='Site visit',advance_amount='50',advance_currency='ron'),company_id=cid,items=[item,dict(item,source_id=2,paid_by='company')])
        for bad in [dict(item,vat_amount='128'),dict(item,claimed_amount='151'),dict(item,source_id=2)]:
            with pytest.raises(ValueError):ex.create_report(request,dict(body,items=[bad,body['items'][1]]),user,db)
        assert not reservations
        rid=ex.create_report(request,body,user,db)['id']
        assert len(reservations)==1 and ex.reports(user,db)[0]['id']==rid
        ex.update_company(cid,dict(name='Atlas',logo_data=None),user,db)
        assert ex.companies(user,db)[0]['logo_data'] is None
        ex.remove_company(cid,user,db)
        with pytest.raises(HTTPException):ex.report(rid,other,db)
        with pytest.raises(HTTPException):ex.report_pdf(rid,other,db)
        saved=ex.report(rid,user,db)
        assert saved['company']['logo_data']==profile['logo_data']
        assert saved['reimbursement']=={'RON':'75.20'} and saved['totals']=={'RON':'250.40'}
        from datetime import datetime
        pdf=expense_pdf.render_expense_pdf(db,1,rid,saved,datetime(2026,12,15))
        (tmp_path/'expense.pdf').write_bytes(pdf.getvalue())
        first=PdfReader(pdf).pages[0]
        assert len(first.images)==2
        assert 'Powered by Pruvs' in first.extract_text()
        assert 'Powered by Pruvs' not in PdfReader(pdf).pages[1].extract_text()
        assert first['/Annots'][0].get_object()['/A']['/URI']=='https://pruvs.io/' 
        assert 'Client A' in first.extract_text() and '75.20' in first.extract_text()
        del saved['company']['logo_data']
        assert len(PdfReader(expense_pdf.summary_pdf(rid,saved,datetime.now(),[])).pages[0].images)==1
