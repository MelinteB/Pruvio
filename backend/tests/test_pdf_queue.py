"""Integration checks against a disposable PostgreSQL database only."""
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

@unittest.skipUnless(os.getenv('PRUVS_QUEUE_CI')=='1','requires disposable Postgres')
class QueueTest(unittest.TestCase):
    def test_queue(self):
        import sys
        from sqlalchemy import text
        from fastapi import HTTPException
        from app.db.database import engine,SessionLocal
        self.assertEqual(engine.url.database,'queue_test')
        self.assertEqual(engine.url.host,'localhost')
        with engine.begin() as conn:
            conn.execute(text('CREATE TABLE users (id INTEGER PRIMARY KEY)'))
            conn.execute(text('CREATE TABLE pruvs_expense_reports(id INTEGER PRIMARY KEY,user_id INTEGER,company_id INTEGER,title TEXT,snapshot_json TEXT,created_at timestamp default now())'))
            conn.execute(text('INSERT INTO users SELECT generate_series(1,20)'))
            conn.execute(text("INSERT INTO pruvs_expense_reports(id,user_id,title,snapshot_json) SELECT id,id,'Example','{}' FROM users"))
            conn.exec_driver_sql(Path('migrations/c1_pdf_jobs.sql').read_text())
        import importlib, pkgutil, app.models
        for module in pkgutil.iter_modules(app.models.__path__):
            importlib.import_module("app.models."+module.name)
        from app.react_app import pdf_jobs as q
        def submit(uid):
            with SessionLocal() as db:
                return q.submit({'report_id':uid,'scans':False},[SimpleNamespace(id=uid)],db)['id']
        with ThreadPoolExecutor(12) as pool:
            same=list(pool.map(submit,[1]*32))
            others=list(pool.map(submit,range(2,21)))
        self.assertEqual(len(set(same)),1)
        self.assertEqual(len(set(others)),19)
        with SessionLocal() as db:
            self.assertEqual(db.query(q.Job).count(),20)
            with self.assertRaises(HTTPException):
                q.status(same[0],[SimpleNamespace(id=2)],db)
            first=q.claim(db)
            db.query(q.Job).filter_by(id=first[0]).update({'deadline':q.datetime.utcnow()-q.TTL})
            db.commit()
            second=q.claim(db)
            self.assertEqual(second,(first[0],2))
        data=b'%PDF-'+b'a'*600000
        def render(db,job,output):
            output.write(data)
            output.seek(0)
        with patch.dict(sys.modules,{'app.react_app.expense_pdf':SimpleNamespace(ExportBusy=RuntimeError)}),patch.object(q,'render',render),patch.object(q,'notify') as notify:
            q.process(first)
            q.process(second)
            for _ in range(19):
                self.assertTrue(q.tick())
            self.assertFalse(q.tick())
            self.assertEqual(notify.call_count,20)
        with SessionLocal() as db:
            self.assertEqual(db.query(q.Job).filter_by(state='ready').count(),20)
            self.assertEqual(b''.join(q.chunks(first[0],len(data))),data)
            self.assertEqual(submit(1),same[0])
            with self.assertRaises(HTTPException):
                q.download(first[0],[SimpleNamespace(id=2)],db)
            db.query(q.Job).update({'deadline':q.datetime.utcnow()-q.TTL})
            db.commit()
            self.assertFalse(q.tick(True))
            self.assertEqual(db.query(q.Part).count(),0)
