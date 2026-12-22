"""One outstanding export per owner. Expiring results never include device-only photos."""
import asyncio
import json
import logging
import os
from pathlib import Path
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from tempfile import TemporaryFile
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, Integer, LargeBinary, String, or_, text
from sqlalchemy.exc import IntegrityError

from app.db.database import Base, SessionLocal, get_db
from app.models.expense import ExpenseReport
from app.react_app.auth import current

router = APIRouter(prefix='/api/v1/expenses/pdf-jobs')
log = logging.getLogger('uvicorn.error')
ACTIVE = ('queued','running')
TTL = timedelta(minutes=30)
LEASE = timedelta(minutes=5)
CHUNK = 256 * 1024
PREDICATE = text("state IN ('queued','running')")


class Job(Base):
    __tablename__ = 'pruvs_pdf_jobs'
    id = Column(String(32), primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id',ondelete='CASCADE'), nullable=False)
    report_id = Column(Integer, ForeignKey('pruvs_expense_reports.id',ondelete='CASCADE'), nullable=False)
    revision = Column(Integer,nullable=False)
    lang = Column(String(2),nullable=False)
    scans = Column(Boolean,nullable=False)
    state = Column(String(12),nullable=False)
    attempts = Column(Integer,nullable=False,default=0)
    created = Column(DateTime,nullable=False,default=datetime.utcnow)
    deadline = Column(DateTime,nullable=False)
    bytes = Column(Integer,nullable=False,default=0)
    __table_args__ = (Index('uq_pdf_active','user_id',unique=True,postgresql_where=PREDICATE,sqlite_where=PREDICATE),
                      Index('ix_pdf_pick','state','created'),Index('ix_pdf_user','user_id','created'))


class Part(Base):
    __tablename__ = 'pruvs_pdf_parts'
    job_id = Column(String(32),ForeignKey('pruvs_pdf_jobs.id',ondelete='CASCADE'),primary_key=True)
    seq = Column(Integer,primary_key=True)
    data = Column(LargeBinary,nullable=False)


def info(job):
    if not job:
        return None
    return dict(id=job.id,report_id=job.report_id,revision=job.revision,scans=job.scans,
                lang=job.lang,state=job.state,expires=job.deadline.isoformat()+'Z')


def active(db,uid):
    return db.query(Job).filter(Job.user_id==uid,Job.state.in_(ACTIVE)).first()


def owned_report(db,uid,rid):
    row=db.query(ExpenseReport).filter_by(id=rid,user_id=uid).first()
    if not row:
        raise HTTPException(404,'Expense report not found.')
    return row


@router.post('')
def submit(body:dict,identity=Depends(current),db=Depends(get_db)):
    uid=identity[0].id
    rid=body.get('report_id')
    lang=body.get('lang','en')
    scans=body.get('scans',True)
    if type(rid) is not int or rid<1 or type(scans) is not bool or lang not in ('en','ro'):
        raise HTTPException(400,'Invalid PDF request.')
    row=owned_report(db,uid,rid)
    pending=active(db,uid)
    if pending:
        return info(pending)
    revision=json.loads(row.snapshot_json).get('revision',0)
    if body.get('revision',0)!=revision:
        raise HTTPException(409,'Report changed. Reopen it before exporting.')
    if scans:
        from app.react_app.commerce import account_plan
        if account_plan(db,uid) not in ('plus','business','pro'):
            raise HTTPException(403,'Add device photos locally.')
    previous=db.query(Job).filter_by(user_id=uid,report_id=rid,revision=revision,scans=scans,
        lang=lang,state='ready').filter(Job.deadline>datetime.utcnow()+timedelta(seconds=30)).first()
    if previous:
        return info(previous)
    if db.query(Job).filter(Job.state.in_(ACTIVE)).limit(100).count()>=100:
        raise HTTPException(503,'PDF queue is full. Retry shortly.',headers={'Retry-After':'30'})
    job=Job(id=uuid4().hex,user_id=uid,report_id=rid,revision=revision,lang=lang,scans=scans,
            state='queued',deadline=datetime.utcnow()+TTL)
    db.add(job)
    try:
        db.flush()
        result=info(job)
        db.commit()
        return result
    except IntegrityError:
        db.rollback()
        # A concurrent tab won the partial unique index. Never schedule a second render.
        pending=active(db,uid)
        if pending:
            return info(pending)
        raise HTTPException(409,'Refresh your report.')


@router.get('')
def latest(identity=Depends(current),db=Depends(get_db)):
    uid=identity[0].id
    return info(active(db,uid) or db.query(Job).filter(Job.user_id==uid,
        Job.deadline>datetime.utcnow()).order_by(Job.created.desc()).first())


@router.get('/{job_id}')
def status(job_id:str,identity=Depends(current),db=Depends(get_db)):
    job=db.query(Job).filter_by(id=job_id,user_id=identity[0].id).first()
    if not job or (job.state not in ACTIVE and job.deadline<=datetime.utcnow()):
        raise HTTPException(404,'PDF unavailable.')
    return info(job)


def chunks(job_id,count):
    # No database connection is held between network writes.
    for seq in range((count+CHUNK-1)//CHUNK):
        with SessionLocal() as db:
            data=db.query(Part.data).filter_by(job_id=job_id,seq=seq).scalar()
        if data is None:
            raise RuntimeError('PDF expired during transfer.')
        yield data


@router.get('/{job_id}/download')
def download(job_id:str,identity=Depends(current),db=Depends(get_db)):
    uid=identity[0].id
    job=db.query(Job).filter_by(id=job_id,user_id=uid,state='ready').first()
    if not job or job.deadline<=datetime.utcnow():
        raise HTTPException(404,'PDF expired.')
    row=owned_report(db,uid,job.report_id)
    if json.loads(row.snapshot_json).get('revision',0)!=job.revision:
        raise HTTPException(409,'Report changed. Generate a new PDF.')
    if job.scans:
        from app.react_app.commerce import account_plan
        if account_plan(db,uid) not in ('plus','business','pro'):
            raise HTTPException(403,'Subscription changed.')
    filename=f'pruvs-expense-{job.report_id}'+('' if job.scans else '-summary')+'.pdf'
    return StreamingResponse(chunks(job.id,job.bytes),media_type='application/pdf',headers={
        'Content-Disposition':f'attachment; filename="{filename}"','Content-Length':str(job.bytes),
        'Cache-Control':'private, no-store','Content-Language':job.lang})


def claim(db):
    now=datetime.utcnow()
    job=db.query(Job).filter(or_(Job.state=='queued',(Job.state=='running')&(Job.deadline<now))).order_by(
        Job.created).with_for_update(skip_locked=True).first()
    if not job:
        return None
    if job.attempts>=3 or job.created+TTL<now:
        job.state='failed'
        job.deadline=now+TTL
        db.commit()
        return None
    job.state='running'
    job.attempts+=1
    job.deadline=now+LEASE
    pair=job.id,job.attempts
    db.commit()
    return pair


def notify(db,job):
    from app.services.push_service import enqueue
    ro=job.lang=='ro'
    event=enqueue(db,job.user_id,'receipt_pdf_ready','Decontul PDF este gata' if ro else 'Expense PDF ready',
            'Deschide decontul pentru descărcare.' if ro else 'Open your report to download the PDF.',
            f'/expenses/{job.report_id}?pdf={job.id}')
    event.expires_at=job.deadline


def render(db,job,output):
    from app.react_app.expense_pdf import render_expense_pdf,summary_pdf
    row=owned_report(db,job.user_id,job.report_id)
    snap=json.loads(row.snapshot_json)
    if snap.get('revision',0)!=job.revision:
        raise ValueError('Changed report')
    snap['items'].sort(key=lambda i:(i.get('expense_date',''),i.get('case_id',0),i.get('source_id',0)))
    if job.scans:
        from app.react_app.commerce import account_plan
        if account_plan(db,job.user_id) not in ('plus','business','pro'):
            raise ValueError('Plan changed')
        render_expense_pdf(db,job.user_id,row.id,snap,row.created_at,job.lang,destination=output)
    else:
        output.write(summary_pdf(row.id,snap,row.created_at,None,job.lang).getbuffer())
    output.seek(0)


def process(pair):
    from app.react_app.expense_pdf import ExportBusy
    key,attempt=pair
    clock=time.monotonic()
    match=dict(id=key,state='running',attempts=attempt)
    try:
        with TemporaryFile() as output:
            with SessionLocal() as db:
                job=db.query(Job).filter_by(**match).first()
                if not job:
                    return
                render(db,job,output)
            with SessionLocal() as db:
                job=db.query(Job).filter_by(**match).with_for_update().first()
                if not job:
                    return
                row=owned_report(db,job.user_id,job.report_id)
                if json.loads(row.snapshot_json).get('revision',0)!=job.revision:
                    raise ValueError('Changed report')
                seq=0
                while data:=output.read(CHUNK):
                    db.add(Part(job_id=key,seq=seq,data=data))
                    db.flush()
                    seq+=1
                job.bytes=output.tell()
                if not job.bytes:
                    raise ValueError('Empty PDF')
                job.state='ready'
                job.deadline=datetime.utcnow()+TTL
                try:
                    with db.begin_nested():
                        notify(db,job)
                except Exception as exc:
                    log.warning('pdf_push_error type=%s',type(exc).__name__)
                db.commit()
                log.info('pdf_ready duration_ms=%d attempt=%d',int((time.monotonic()-clock)*1000),attempt)
    except Exception as exc:
        log.warning('pdf_export_error type=%s attempt=%d',type(exc).__name__,attempt)
        with SessionLocal() as db:
            busy=isinstance(exc,ExportBusy)
            retry=busy or (getattr(exc,'status_code',0)==503 and attempt<3)
            db.query(Job).filter_by(**match).update(dict(state='running' if retry else 'failed',
                attempts=attempt-int(busy),deadline=datetime.utcnow()+(timedelta(seconds=5) if retry else TTL)))
            db.commit()


def tick(clean=False):
    with SessionLocal() as db:
        if clean:
            db.query(Job).filter(Job.state.in_(('ready','failed')),Job.deadline<=datetime.utcnow()).delete(synchronize_session=False)
            db.commit()
            try:
                root=Path("/sys/fs/cgroup")
                used=int((root/"memory.current").read_text())
                limit=int((root/"memory.max").read_text())
                if used>limit*.80:
                    log.warning("memory_pressure percent=%d",100*used/limit)
            except (OSError,ValueError):
                pass
            depth=db.query(Job).filter(Job.state.in_(ACTIVE)).count()
            (log.warning if depth>10 else log.info)('pdf_queue outstanding=%d',depth)
        pair=claim(db)
    if pair:
        process(pair)
    return bool(pair)


async def loop(stop):
    pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='pdf-export')
    last=0
    if os.getenv('PRUVS_PLATFORM_COMBINED_PRODUCTION')=='true':
        asyncio.get_running_loop().run_in_executor(None,verify_live_offers)
    try:
        while not stop.is_set():
            delay=2
            try:
                now=time.monotonic()
                clean=now-last>=60
                if await asyncio.get_running_loop().run_in_executor(pool,tick,clean):
                    delay=0
                if clean:
                    last=now
            except Exception as exc:
                log.error('pdf_queue_unavailable type=%s',type(exc).__name__)
                delay=10
            if delay:
                try:
                    await asyncio.wait_for(stop.wait(),delay)
                except asyncio.TimeoutError:
                    pass
    finally:
        pool.shutdown(wait=False,cancel_futures=True)


def verify_live_offers():
    """Read-only production readiness signal. Never log prices, credentials or customer data."""
    from app.react_app.billing import stripe_sdk
    from app.react_app.plan_catalog import plan_catalog
    from app.react_app.staging_stripe_catalog import verify_price
    try:
        with SessionLocal() as db:
            plans=plan_catalog(db)
        stripe=stripe_sdk(timeout=5)
        for key in ('plus','business'):
            offer=plans[key]
            verify_price(stripe,offer['stripe_price_id'],'core',key,offer['price_minor'],
                         offer['interval'],offer['interval_count'],offer['currency'],live=True)
        log.info('stripe_live_offers verified plus=true pro=true')
    except Exception as exc:
        log.warning('stripe_live_offers unavailable type=%s',type(exc).__name__)
