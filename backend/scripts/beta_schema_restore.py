"""Restore rehearsal against Core's actual models in a disposable local cluster."""
import importlib
import os
import pkgutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import app.models
from app.db.database import Base
from app.models.user import User
from app.models.case import Case
from app.models.document import Document
from app.models.receipt_item import ReceiptItem
from app.models.split_bill_session import SplitBillSession
from app.models.split_bill_participant import SplitBillParticipant
from app.models.pruvs_billing import PruvsCheckoutAttempt, PruvsStripeEvent, PruvsInvoiceEmail
from app.models.pruvs_commerce import CreditEntry


def local(name):
    if os.getenv("CI") != "true" or not os.environ["PGHOST"].startswith("/tmp/"):
        raise RuntimeError("Only use in the isolated CI cluster")
    return create_engine("postgresql+psycopg:///"+name,connect_args={"host":os.environ["PGHOST"]})


def seed(db):
    for i in range(25):
        user=User(phone_number=f"fixture-{i}",username=f"tester{i}",name="Test",status="active")
        db.add(user)
        db.flush()
        case=Case(user_id=user.id)
        db.add(case)
        db.flush()
        doc=Document(case_id=case.id,stored_filename="sample.png",path="synthetic",document_type="receipt")
        bill=SplitBillSession(case_id=case.id,owner_user_id=user.id,token=f"fixture-{i}")
        db.add_all([bill,doc])
        db.flush()
        db.add_all([
            ReceiptItem(case_id=case.id,document_id=doc.id,name="Cafea",total_price=12.37),
            SplitBillParticipant(session_id=bill.id,user_id=user.id,display_name="Owner",participant_token=f"test{i}"),
            PruvsCheckoutAttempt(user_id=user.id,attempt_key=f"test{i}",mode="test",request_json="{}"),
            PruvsStripeEvent(event_id=f"evt_fixture_{i}",event_type="invoice.paid"),
            CreditEntry(user_id=user.id,delta=-1,reason="scan",reference=f"test{i}"),
            PruvsInvoiceEmail(invoice_id=f"in_fixture_{i}",user_id=user.id,email="test@example.invalid",state="sent")
        ])
    db.commit()


def snapshot(engine):
    from sqlalchemy import inspect
    with engine.connect() as conn:
        return {name:conn.execute(text(
            'SELECT row_to_json(row_data)::text FROM "' + name.replace('"','""') +
            '" AS row_data ORDER BY 1')).scalars().all()
            for name in inspect(engine).get_table_names()}


def run():
    for m in pkgutil.iter_modules(app.models.__path__):
        importlib.import_module("app.models."+m.name)
    source=local("rehearsal")
    Base.metadata.create_all(source)
    with Session(source) as db:
        seed(db)
    original=snapshot(source)
    assert len(original["receipt_items"])==25
    source.dispose()
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/"copy.dump"
        subprocess.run(["pg_dump","-Fc","-f",str(path),"rehearsal"],check=True)
        started=monotonic()
        subprocess.run(["createdb","restored"],check=True)
        subprocess.run(["pg_restore","--exit-on-error","--single-transaction","-d","restored",str(path)],check=True)
        restored=local("restored")
        assert original==snapshot(restored)
        with Session(restored) as db:
            for duplicate in [PruvsStripeEvent(event_id="evt_fixture_0",event_type="invoice.paid"),
                              CreditEntry(user_id=1,delta=-1,reason="scan",reference="test0")]:
                try:
                    db.add(duplicate)
                    db.flush()
                except IntegrityError as exc:
                    db.rollback()
                    assert exc.orig.sqlstate=="23505"
                else:
                    raise RuntimeError("Lost unique constraint")
            assert db.query(PruvsInvoiceEmail).filter_by(state="sent").count()==25
            assert db.query(SplitBillParticipant).join(SplitBillSession).count()==25
            added=Case(user_id=1)
            db.add(added)
            db.flush()
            assert added.id>25
            db.rollback()
        print("Verified",len(original),"tables,",sum(map(len,original.values())),"rows, duplicate protections and sequences in",round(monotonic()-started,2),"seconds")


if __name__=="__main__":
    run()
