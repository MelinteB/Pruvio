"""Verify that the React build matches the source files and backend release."""
import hashlib
import json
import re
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "frontend"
try:
    manifest = json.loads((root / "dist/build-manifest.json").read_text(encoding="utf-8"))
    release_source = (root.parent / "app/reliability.py").read_text(encoding="utf-8")
    version = re.search(r'^RELEASE = "([0-9]+\.[0-9]+\.[0-9]+)"$', release_source, re.M)
    if not version or manifest.get("version") != version.group(1):
        raise ValueError("Build manifest release differs from the backend release.")
    for kind in ("source", "assets"):
        for relative, wanted in manifest[kind].items():
            file = (root / relative).resolve()
            if not file.is_relative_to(root.resolve()):
                raise ValueError("Invalid build path")
            if not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest() != wanted:
                raise ValueError(f"React build is stale or missing: {relative}. Run npm ci && npm run build in backend/frontend.")
    print("Pruvs React production build verified.")
except (OSError, KeyError, ValueError, TypeError) as e:
    print(f"BUILD CHECK FAILED: {e}", file=sys.stderr)
    sys.exit(1)

# Temporary production build check. No real DB session, no receipt content in logs.
import os
if os.getenv('RENDER_SERVICE_ID') == 'srv-daconah5efls73f64410' and os.getenv('PRUVS_QA_OCR_KEY'):
    import logging, tempfile, contextlib, io
    from types import SimpleNamespace
    from unittest.mock import MagicMock,patch
    sys.path.insert(0,str(root.parent))
    def probe():
        from cryptography.fernet import Fernet
        from app.services import azure_receipt_direct_service as az, receipt_review as rv, receipt_vision as vis
        from app.services.receipt_recovery import cents,number
        data=Fernet(os.environ['PRUVS_QA_OCR_KEY'].encode()).decrypt(
            ''.join(os.environ.get(f'PRUVS_QA_OCR_{i}','') for i in range(12)).encode(),ttl=3600)
        expected=[101,18,101,18,1479,899,1999,1999,1999,4999,1949,1949,1949,5999,1899,499,499,1499,499,899,899,1537,1349,1299,1999,1149,499,699,861,-246,999,1999,749,1727,849,1499,1499,1499]
        def score(items):
            totals=[cents(i['total_price']) for i in items]
            computed=[cents(number(i['unit_price'] or 0)*number(i['quantity'] or 1)) for i in items]
            net=expected[:28]+[expected[28]+expected[29]]+expected[30:]
            reference=net if len(totals)==len(net) else expected
            wrong=[i+1 for i,(x,y) in enumerate(zip(totals,reference)) if x!=y]
            return dict(lines=len(items),sum_cents=sum(totals),computed_cents=sum(computed),
                        exact=totals in (net,expected),mismatches=wrong,negative=sum(x<0 for x in totals),
                        bad_extensions=[i+1 for i,(x,y) in enumerate(zip(totals,computed)) if x!=y])
        report={}
        def translation(names):
            return SimpleNamespace(error=None,translated_names={},source_language=None)
        with tempfile.TemporaryDirectory() as folder:
            f=Path(folder)/'scan.jpg'
            f.write_bytes(data)
            db=MagicMock()
            doc=SimpleNamespace(id=1,case_id=1,path=str(f))
            db.query.return_value.filter.return_value.first.return_value=doc
            db.query.return_value.filter.return_value.all.return_value=[]
            with patch.object(az,'translate_receipt_item_names',translation),patch.object(az,'ExternalOCRRequest',side_effect=lambda **kw:SimpleNamespace(id=1,**kw)),patch.object(az,'ReceiptItem',side_effect=lambda **kw:SimpleNamespace(id=1,created_at=None,**kw)),patch.object(az,'_openai_receipt_fallback_enabled',return_value=False):
                result=az.process_document_with_azure_receipt_direct(db,1)
            report.update(target=cents(result['receipt_total']),valid=result['is_valid'],
                          columns=bool(result.get('_receipt_columns')),azure=score(result['items']))
            if not result['is_valid']:
                read=vis._read
                def traced(*args):
                    try:
                        reading=read(*args)
                    except Exception as exc:
                        report['error']=type(exc).__name__
                        raise
                    report['detail']=bool(vis._long_details(args[0]))
                    report['model']=os.getenv('OPENAI_RECEIPT_VERIFY_MODEL') or 'auto'
                    if reading:
                        report['currencies']=[str(x)[:7] for x in (reading.currency,result.get('currency'))]
                        report['repeat']=[i for i in range(1,len(reading.items)-1) if vis._name(reading.items[i-1].name)==vis._name(reading.items[i].name)==vis._name(reading.items[i+1].name)]
                        report['total_match']=cents(reading.total)==report['target']
                        report['vision_complete']=reading.complete
                        report['vision_count']=len(reading.items)
                        try:
                            report['vision']=score([dict(total_price=(-1 if i.discount else 1)*number(i.total),unit_price=(-1 if i.discount else 1)*number(i.unit_price),quantity=i.quantity) for i in reading.items])
                        except Exception:
                            report['format_error']=True
                    return reading
                with patch.object(vis,'_read',traced),patch.object(rv,'ReactChallenge') as challenge:
                    challenge.expires_at.__le__.return_value=True
                    draft=rv.offer_review(db,1,data,result)
                if draft:
                    report['source']=draft.get('review_source','azure')
                    report['review']=score(draft['items'])
            return report
    logging.disable(logging.CRITICAL)
    try:
        with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            outcome=probe()
        print('OCR QA report',json.dumps(outcome))
    except Exception as error:
        print('OCR QA exception',type(error).__name__,[(Path(t.filename).name,t.lineno) for t in __import__('traceback').extract_tb(error.__traceback__)[-5:]])
    finally:
        logging.disable(logging.NOTSET)
