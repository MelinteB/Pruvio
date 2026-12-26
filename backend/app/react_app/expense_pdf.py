"""Printable expense report with the saved original documents as annexes."""
from io import BytesIO
from decimal import Decimal
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.graphics import renderPDF
from base64 import b64decode
from app.react_app.expense_logo import PREFIX
from app.react_app.expense_language import ReportLanguage
from reportlab.platypus import Image as ReportImage
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore
import gc
from pypdf.generic import ArrayObject, NameObject
from app.services.receipt_storage import is_cloud, read_paid
from xml.sax.saxutils import escape

from PIL import Image, ImageOps, UnidentifiedImageError
from pypdf import PdfReader, PdfWriter, Transformation
from pypdf.errors import PdfReadError
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
from reportlab.pdfgen import canvas


from app.models.case import Case
from app.models.document import Document
from app.services.document_service import resolve_document_path

FONTS = Path(__file__).with_name('fonts')
pdfmetrics.registerFont(TTFont('Pruvs', str(FONTS / 'DejaVuSans.ttf')))
pdfmetrics.registerFont(TTFont('PruvsBold', str(FONTS / 'DejaVuSans-Bold.ttf')))
pdfmetrics.registerFontFamily('Pruvs', normal='Pruvs', bold='PruvsBold')
NAVY = colors.HexColor('#14264c')
BLUE = colors.HexColor('#0756df')


def safe(value):
    return escape(''.join(c if c.isprintable() else ' ' for c in str(value if value is not None else '')))


CORE_URL = 'https://pruvs.io/'
BRAND = Path(__file__).resolve().parents[1] / 'static' / 'pruvs-logo.png'


def page_number(c, doc):
    """Report pages only. Never stamp original merchant documents."""
    c.saveState()
    right = A4[0] - 17 * mm
    c.setStrokeColor(colors.HexColor('#dce4ef'))
    c.line(17 * mm, 33 * mm, right, 33 * mm)
    c.setFont('Pruvs', 8)
    c.setFillColor(NAVY)
    c.drawString(17 * mm, 17 * mm, f'{doc.label("Expense report").upper()}    #{doc.report_id}     /     {doc.page}')
    size = 25 * mm
    qr = Drawing(size, size)
    qr.add(QrCodeWidget(CORE_URL, barWidth=size, barHeight=size, barLevel='M', barBorder=4))
    renderPDF.draw(qr, c, right-size, 6*mm)
    c.drawImage(str(BRAND), right-size-27*mm, 12*mm, width=26*mm, height=9.45*mm,
                preserveAspectRatio=True, mask='auto')
    c.drawRightString(right-size-1*mm, 23*mm, doc.label('Powered by Pruvs'))
    c.linkURL(CORE_URL, (right-size-28*mm, 6*mm, right, 31*mm), relative=0)
    c.restoreState()


def receipt_link(report_id, snapshot, number):
    # Before the first edit, older links use the original ordinal.
    if snapshot.get('revision'):
        return f"{CORE_URL}expenses/{report_id}?case={snapshot['items'][number-1]['case_id']}"
    return f'{CORE_URL}expenses/{report_id}?receipt={number}'


def summary_pdf(report_id, snapshot, created_at, annexes, lang='en', *, local=False):
    tr = ReportLanguage(lang)
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=A4, leftMargin=16*mm, rightMargin=16*mm,
                            topMargin=16*mm, bottomMargin=36*mm,
                            title=f"{tr('Expense report')} {report_id} | {snapshot['title']}", author="Pruvs")
    doc.report_id = report_id
    doc.label = tr
    navy, blue, muted = '#14264c', '#0756df', '#495e76'
    width = doc.width - 12
    company, details, items = snapshot['company'], snapshot['details'], snapshot['items']
    ref = snapshot.get('reference_conversion')
    def p(value, size=8, bold=False, ink=navy, align=0, href=None):
        style = ParagraphStyle('cell', fontName='PruvsBold' if bold else 'Pruvs',
                               fontSize=size, leading=size*1.38, textColor=colors.HexColor(ink),
                               alignment=align, splitLongWords=True)
        text = safe(value)
        if href:
            text = f'<link href="{href}" color="{blue}"><u>{text}</u></link>'
        return Paragraph(text, style)

    def table(labels, rows, ratios, numeric=(), highlight=False):
        head = [p(tr(label), 7, True, '#ffffff', 2 if n in numeric else 0)
                for n, label in enumerate(labels)]
        grid = Table([head, *rows], colWidths=[width*r/100 for r in ratios],
                     repeatRows=1, splitInRow=1, hAlign='LEFT')
        grid.setStyle(TableStyle([
            ('BACKGROUND',(0,0),(-1,0),NAVY),
            ('VALIGN',(0,0),(-1,-1),'TOP'),
            ('TOPPADDING',(0,0),(-1,-1),6), ('BOTTOMPADDING',(0,0),(-1,-1),6),
            ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f4f7fc')]),
            ('LINEBELOW',(0,0),(-1,-1),.35,colors.HexColor('#dce4ee')),
            *([('BACKGROUND',(-1,1),(-1,-1),colors.HexColor('#eaf2ff'))] if highlight else [])
        ]))
        return grid

    def section(title):
        heading = p(tr(title), 10, True)
        heading.keepWithNext = True
        heading.spaceBefore, heading.spaceAfter = 13, 6
        story.append(heading)

    def line(label, *parts):
        content = '   /   '.join(str(v) for v in parts if v)
        if content:
            story.extend([Spacer(1,3), p(f'{tr(label)}   ·   {content}', 8, False, muted)])

    def cash(number, bold=False, color=navy):
        return p(tr.money(number), 7.5, bold, color, 2)

    logo = company.get('logo_data')
    story = []
    if logo and logo.startswith(PREFIX):
        picture = ReportImage(BytesIO(b64decode(logo[len(PREFIX):], validate=True)), mask='auto')
        scale = min(50*mm/picture.imageWidth, 16*mm/picture.imageHeight)
        picture.drawWidth = picture.imageWidth * scale
        picture.drawHeight = picture.imageHeight * scale
        picture.hAlign = 'LEFT'
        story.extend([picture, Spacer(1,5)])
    stamp = created_at.strftime('%d.%m.%Y' if tr.ro else '%d %b %Y')
    story += [p(f"{tr('Expense report').upper()}    /    #{report_id}      •      {stamp}", 8, True, blue),
              Spacer(1,4), p(snapshot['title'], 18, True), Spacer(1,4),
              p('   /   '.join(filter(None,[company.get('name'),snapshot.get('employee'),
                                           snapshot.get('trip_profile')])), 10, True)]
    dates = sorted(i['expense_date'] for i in items if i.get('expense_date'))
    period = '  –  '.join(tr.day(d) for d in dict.fromkeys(dates[:1]+dates[-1:]))
    line('Expense period', period, tr.count(len(items)))
    section('Settlement by currency')
    settlement = []
    vat = {}
    for item in items:
        code = item['currency']
        vat[code] = vat.get(code, Decimal(0)) + Decimal(item.get('vat_amount') or '0')
    for code,total in sorted(snapshot['totals'].items()):
        employee = Decimal(snapshot['employee_paid'].get(code,'0'))
        balance = Decimal(snapshot['reimbursement'].get(code,'0'))
        direction = 'Return to company' if balance < 0 else 'Reimburse employee' if balance else 'No balance'
        color = '#924212' if balance < 0 else blue
        settlement.append([p(code,8,True),cash(total,True),cash(vat.get(code,0)),
                           cash(Decimal(total)-employee),cash(employee),cash(employee-balance),
                           [cash(abs(balance),True,color),p(tr(direction),6.6,False,color,2)]])
    story.append(table(['Unit','Claim','VAT included','Company paid','Employee paid','Advance','Balance'],
                       settlement,[10,13,13,15,15,13,21],range(1,7),True))
    if ref and any(c != ref['currency'] for c in snapshot['totals']):
        story.extend([Spacer(1,6),p(f"{tr('Indicative claim total')}    {tr.money(ref['total'])} {ref['currency']}",9,True,blue)])
        line('Settlement', tr('Use original currencies above. Reference rates are listed below.'))
    section('Company and assignment')
    line('Company', company.get('name'), company.get('department'))
    line('Address', company.get('address'), company.get('country'))
    line('Registration', *[f"{tr(label)} {company[key]}" for label,key in
         [('Tax ID','tax_id'),('VAT','vat_number'),('Reg.','registration_number')] if company.get(key)])
    line('Purpose',details.get('purpose'))
    line('From',details.get('origin'),tr.day(details.get('departure_date')))
    line('To',details.get('destination'),tr.day(details.get('return_date')))
    for key,label in [('project','Project'),('cost_center','Cost center'),('approver','Approver')]:
        line(label,details.get(key))
    for key,value in details.items():
        if key not in {'purpose','origin','destination','departure_date','return_date','project',
                       'cost_center','approver','advance_currency','advance_amount'}:
            line(key.replace('_',' ').capitalize(),value)
    section('Itemized expenses')
    rows = []
    for n,item in enumerate(items,1):
        # Only the report owner can resolve a link outside the PDF. Never embed a storage URL.
        href = receipt_link(report_id,snapshot,n)
        supplier = [p(item.get('merchant') or tr('Receipt'),8,True,href=href)]
        for label,key in [('Ref','invoice_number'),('Purpose','business_reason'),('Notes','notes')]:
            if item.get(key):
                supplier.append(p(f'{tr(label)} · {item[key]}',7,False,muted))
        category = [p(tr(item.get('category','').replace('_',' ').capitalize()),7.5),
                    p(tr(item.get('paid_by','').capitalize()),7,False,muted)]
        code = item['currency']
        claim = [cash(item['claimed_amount'],True),p(code,7,False,muted,2)]
        if ref and code != ref['currency'] and item.get('converted_amount'):
            claim.append(p(f"{tr.money(item['converted_amount'])} {ref['currency']}",6.8,False,blue,2))
            if item.get('fx_date'):
                claim.append(p(f"{(item.get('fx_provider') or (ref or {}).get('provider') or 'ECB').upper()} {tr.day(item['fx_date'])}",6.5,False,muted,2))
            elif item.get('fx_manual'):
                claim.append(p(tr('Manual rate'),6.5,False,muted,2))
        rows.append([p(n,7,True,blue),[p(tr.day(item.get('expense_date','')),7),
                     p(tr('Split share' if item.get('kind')=='bill' else 'Receipt'),7,False,muted)],
                     supplier,category,claim,cash(item.get('vat_amount') or 0)])
    story.append(table(['#','Date / source','Supplier and details','Category / payer','Claim','VAT'],
                       rows,[7,15,31,17,16,14],(4,5)))
    if ref:
        rates = dict.fromkeys((i['currency'],i['fx_rate'],'Manual rate' if i.get('fx_manual') else
                 (i.get('fx_provider') or ref.get('provider') or 'ECB').upper(),i.get('fx_date'))
                 for i in items if i.get('fx_rate') and i['currency'] != ref['currency'])
        if rates:
            section('Reference rates')
            if ref.get('date_mode') == 'fixed':
                line('Exchange rate date',tr.day(ref['rate_date']))
            elif ref.get('date_mode') == 'expense':
                line('Exchange rate date',tr('Each expense date'))
            for code,rate,provider,day in rates:
                rate_text = str(rate).replace('.', ',') if tr.ro else rate
                line(provider,f"1 {code} = {rate_text} {ref['currency']}",tr.day(day))
            if ref.get('source_url'):
                story.append(p(ref['source_url'],7,False,muted))
    section('Review and approval')
    story.append(KeepTogether([p(tr('Verify receipts, VAT, business purpose and applicable company policy before signing. Split claims cover only the selected share.'),7.5,False,muted),
        Spacer(1,20),p(tr('Prepared by ____________________      Approved by ____________________      Date ______________'),8,True)]))
    if local:
        line('Source documents', 'Fotografiile sunt adăugate manual pe dispozitiv. În planul Free, acestea nu se păstrează în cloud.'
             if tr.ro else 'Receipt photos are added manually on the device. Free accounts do not store receipt photos in the cloud.')
    elif annexes is None:
        line('Summary only',tr('Source documents are excluded from this copy.'))
    else:
        section('Source documents')
        attached = [n for n,(path,_,_) in enumerate(annexes,1) if path]
        if attached or any(status=='local' for _,status,_ in annexes):
            story.append(p(tr('Select a supplier to open the attached receipt.'),8,False,blue))
            for idx,n in enumerate(attached,1):
                line(f"{tr('Attachment')} {idx}",f"#{n}",items[n-1].get('merchant') or tr('Receipt'))
        if len(attached)+sum(status=='local' for _,status,_ in annexes)<len(items):
            story.append(p(tr('Source unavailable or held by another account.')+' '+
                           tr('Select a supplier to open the private report and add a missing photo.'),8,False,muted))
    doc.build(story,onFirstPage=page_number,onLaterPages=page_number)
    output.seek(0)
    return output


def _preview_jpeg(path, target):
    """Bound pixel work before rotation, strip metadata and keep the original private."""
    with Image.open(path) as opened:
        if opened.width * opened.height > 40_000_000:
            raise ValueError('Image dimensions exceed the safe PDF limit.')
        rotated = opened.getexif().get(274) in (5, 6, 7, 8)
        bounds = (3000, 1800) if rotated else (1800, 3000)
        # JPEG draft uses the decoder to reduce large camera images before RGB allocation.
        if opened.format == 'JPEG':
            ratio = max(1, 1.25 * max(opened.width / bounds[0], opened.height / bounds[1]))
            opened.draft('RGB', (max(1,int(opened.width/ratio)), max(1,int(opened.height/ratio))))
        elif opened.width * opened.height > 20_000_000:
            raise ValueError('Image dimensions exceed the safe PDF limit.')
        opened.thumbnail(bounds, Image.Resampling.LANCZOS)
        with ImageOps.exif_transpose(opened) as image:
            if image.mode in ('RGB','L'):
                image.save(target, 'JPEG', quality=89)
            else:
                with image.convert('RGBA') as rgba, Image.new('RGB', image.size, 'white') as background:
                    background.paste(rgba, mask=rgba.getchannel('A'))
                    background.save(target, 'JPEG', quality=89)
            return image.size


def image_pdf(path, report_id=None, number=None, item=None, lang='en'):
    """Fit the complete photograph within a single A4 page without cropping."""
    output = BytesIO()
    c = canvas.Canvas(output, pagesize=A4)
    with TemporaryDirectory(prefix='pruvs-a4-') as folder:
        jpeg = Path(folder) / 'receipt.jpg'
        width, height = _preview_jpeg(path, jpeg)
        tr = ReportLanguage(lang)
        available_w,available_h=A4[0]-34*mm,A4[1]-50*mm
        if item:
            c.setFont('PruvsBold',10)
            c.setFillColor(NAVY)
            label = f"{tr('Expense report')} #{report_id}    /    {tr('Expense')} #{number}"
            c.drawString(17*mm,A4[1]-14*mm,label)
            c.setFont('Pruvs',9)
            c.drawRightString(A4[0]-17*mm,A4[1]-14*mm,
                              f"{tr.day(item.get('expense_date',''))}    /    {tr.money(item['claimed_amount'])} {item['currency']}")
            c.setStrokeColor(colors.HexColor('#dce4ef'))
            c.line(17*mm,A4[1]-18*mm,A4[0]-17*mm,A4[1]-18*mm)
        scale=min(available_w/width,available_h/height)
        w,h=width*scale,height*scale
        c.drawImage(str(jpeg),(A4[0]-w)/2,(A4[1]-h)/2,width=w,height=h)
        c.showPage()
    c.save();output.seek(0)
    return output


# Bound simultaneous scan exports per worker. Summary-only downloads bypass this slot.
_scan_slot = BoundedSemaphore(1)


def render_expense_pdf(db, uid, report_id, snapshot, created_at, lang='en', *, manual_rows=(), destination=None):
    if not _scan_slot.acquire(blocking=False):
        raise ExportBusy
    try:
        with TemporaryDirectory(prefix='pruvs-expenses-') as folder:
            return _assemble(db,uid,report_id,snapshot,created_at,lang,Path(folder),manual_rows,destination)
    finally:
        try:
            # Release pypdf's cyclic object graphs before another export starts.
            gc.collect()
        finally:
            _scan_slot.release()


class ExportTooLarge(Exception):
    pass


class ExportBusy(Exception):
    pass


def _assemble(db,uid,report_id,snapshot,created_at,lang,folder,manual_rows,destination):
    """Use the immutable report snapshot; never attach another user's private scan."""
    tr = ReportLanguage(lang)
    annexes=[]
    budget=100*1024*1024
    case_ids = {item['case_id'] for item in snapshot['items']}
    owned = {row.id for row in db.query(Case.id).filter(Case.user_id == uid, Case.id.in_(case_ids))}
    attachment_number=0
    for index,item in enumerate(snapshot['items']):
        case_id = item['case_id']
        if case_id not in owned:
            annexes.append((None,tr('Source unavailable or held by another account.'),None))
            continue
        if index in manual_rows:
            annexes.append((None,'local',None))
            continue
        doc=(db.query(Document).filter_by(id=item['document_id'],case_id=case_id).first()
             if item.get('document_id') else
             db.query(Document).filter_by(case_id=case_id).order_by(Document.id.desc()).first())
        # A restore may have replaced the missing original with a new document for the same case.
        if item.get('document_id') and not is_cloud(doc) and resolve_document_path(doc) is None:
            doc=db.query(Document).filter_by(case_id=case_id).order_by(Document.id.desc()).first()
        if is_cloud(doc):
            data=read_paid(doc,user_id=uid,case_id=case_id)
            path=folder / (str(len(annexes))+('.pdf' if data.startswith(b'%PDF-') else '.img'))
            path.write_bytes(data)
            del data
        else:
            path=resolve_document_path(doc)
        if path is None:
            annexes.append((None,tr('Original file unavailable; restore it from the receipt page.'),None))
            continue
        size = path.stat().st_size
        if size>budget:
            raise ValueError('Scanned documents exceed the 100 MB PDF export limit. Make smaller reports.')
        budget-=size
        attachment_number += 1
        annexes.append((path,f"{tr('Attachment')} {attachment_number} · {tr('Original scan attached')}",path.suffix.lower()))
    writer=PdfWriter()
    writer.add_metadata({'/Title': f"{tr('Expense report')} {report_id} | {snapshot['title']}", '/Author':'Pruvs'})
    writer.append(PdfReader(summary_pdf(report_id,snapshot,created_at,annexes,lang)))
    # Collect links only from our summary, never from a merchant PDF.
    links={}
    for page in writer.pages:
        for ref in page.get('/Annots',[]):
            annotation=ref.get_object()
            action=annotation.get('/A')
            if action:
                links.setdefault(str(action.get_object().get('/URI','')),[]).append(annotation)
    embedded_bytes = 0
    for number,(item,(path,status,extension)) in enumerate(zip(snapshot['items'],annexes),1):
        if path is None:continue
        try:
            photo = None if extension=='.pdf' else image_pdf(path,report_id,number,item,lang)
            embedded_bytes += path.stat().st_size if photo is None else photo.getbuffer().nbytes
            if embedded_bytes > 48 * 1024 * 1024:
                raise ExportTooLarge
            document = PdfReader(str(path),strict=False) if photo is None else PdfReader(photo)
            if document.is_encrypted or len(document.pages)>100:
                raise ValueError('Encrypted or oversized PDF source.')
            first=len(writer.pages)
            if not len(document.pages):
                raise ValueError('Empty receipt')
            writer.append(document, outline_item=f'{tr("Expense")} {number} | {tr.day(item.get("expense_date", ""))}')
            if extension == '.pdf':
                # Preserve each original PDF page, including its rotation and box offset.
                for page in writer.pages[first:]:
                    if page.rotation:
                        page.transfer_rotation_to_content()
                    box = page.cropbox
                    w,h = float(box.width),float(box.height)
                    if min(w,h)<=0:
                        raise ValueError('Invalid receipt page.')
                    scale = min(A4[0]/w, A4[1]/h)
                    page.add_transformation(Transformation().translate(-float(box.left),-float(box.bottom))
                        .scale(scale).translate((A4[0]-w*scale)/2,(A4[1]-h*scale)/2))
                    page.mediabox.lower_left = (0,0)
                    page.mediabox.upper_right = A4
                    page.cropbox = page.mediabox
                    # Uploaded links and actions must not overlay the report.
                    page.pop('/Annots',None)
                    page.pop('/AA',None)
            for annotation in links.get(receipt_link(report_id,snapshot,number),[]):
                del annotation['/A']
                annotation[NameObject('/Dest')]=ArrayObject([writer.pages[first].indirect_reference,NameObject('/Fit')])
        except (ValueError,OSError,UnidentifiedImageError,Image.DecompressionBombError,PdfReadError) as exc:
            # A damaged source should not silently produce a partial PDF.
            raise ValueError(f"Cannot attach scan #{number}. Restore or replace its source document.") from exc
    output = destination if destination is not None else BytesIO()
    writer.write(output)
    output.seek(0)
    return output
