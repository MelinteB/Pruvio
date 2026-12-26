"""Local deterministic synthetic till tests. ImageMagick and Tesseract required."""
import csv, io, json, os, re, subprocess, time
from types import SimpleNamespace as Record
from decimal import Decimal
from app.services.receipt_checks import checked_rows, columns
from app.services.receipt_recovery import cents, printed_rows
from scripts.receipt_benchmark import score


def sample(i):
    decimal = "," if i % 2 else "."
    def fmt(x):
        return f"{x/100:.2f}".replace(".", decimal)
    lines = ["BON FISCAL TEST"]
    values = []
    tags = ["decimal"]
    for j,name in enumerate(["LAPTE","PAINE","APA PLATA","MERE","CAFEA","CIOCOLATA"]):
        unit = 240+(i*61+j*101)%1100
        qty = (1+j%2)
        if j==3 and i%3==0:
            qty=Decimal("0.750")
            tags.append("weight")
        amount=int(Decimal(qty*unit).quantize(Decimal(1),rounding="ROUND_HALF_UP"))
        lines.append(f"{qty} x {fmt(unit)}")
        lines.append(f"{name:<25}{fmt(amount):>7}")
        values.append(amount)
    if i%4==0:
        tags.append("discount")
        lines.append(f"{'REDUCERE':<25}{fmt(-150):>7}")
        values.append(-150)
    if i%5==0:
        tags.append("tip")
        lines.extend(["1 x "+fmt(300),f"{'BACSIS':<25}{fmt(300):>7}"])
        values.append(300)
    lines.append(f"{'TOTAL':<25}{fmt(sum(values)):>7}")
    return dict(id=str(i),total_bani=sum(values),items_bani=values,tags=tags,expected_credits=0),lines


def run(i):
    label,lines=sample(i)
    png=subprocess.check_output(["convert","-font","DejaVu-Sans-Mono","-pointsize",str(28+2*(i%3)),
        "-background","white","-fill","black","label:"+"\n".join(lines),"-bordercolor","white","-border","25",
        "-rotate",str((i%5-2)*.3),"png:-"])
    start=time.monotonic()
    tsv=subprocess.check_output(["tesseract","stdin","stdout","--psm","6","tsv"],input=png,
        env={**os.environ,"OMP_THREAD_LIMIT":"1"}).decode()
    words=[]
    groups={}
    for w in csv.DictReader(io.StringIO(tsv),delimiter="\t",quoting=csv.QUOTE_NONE):
        if not w["text"].strip():continue
        x,y,a,b=[int(w[k]) for k in ("left","top","width","height")]
        words.append(Record(content=w["text"],polygon=[x,y,x+a,y,x+a,y+b,x,y+b]))
        groups.setdefault((w["block_num"],w["par_num"],w["line_num"]),[]).append(words[-1])
    boxes=[]
    for group in groups.values():
        l,r=group[0].polygon,group[-1].polygon
        boxes.append(Record(content=" ".join(w.content for w in group),polygon=l[:2]+r[2:6]+l[6:]))
    pages=[Record(words=words,lines=boxes)]
    text=boxes[-1].content if boxes else ""
    hit=re.fullmatch(r"TOTAL\s+(\d+[.,]\d{2})",text,re.I)
    total=hit[1].replace(",",".") if hit else None
    rows=checked_rows(columns(pages,total),total,"RON") or printed_rows(pages,total,"RON")
    scan=dict(id=str(i),accepted=bool(rows),provider_calls=0,cost_micros_ron=0,credits=0,
              elapsed_ms=int((time.monotonic()-start)*1000),total_bani=cents(total) if total else None,
              items_bani=[cents(row["total_price"]) for row in rows],corrections=0)
    return label,scan


if __name__=="__main__":
    labels,scans=zip(*(run(i) for i in range(100)))
    print(json.dumps(score(labels,scans)))
    assert all(not b["accepted"] or (a["items_bani"]==b["items_bani"] and a["total_bani"]==b["total_bani"]) for a,b in zip(labels,scans))
