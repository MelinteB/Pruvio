"""Local-only capacity rehearsal. No live HTTP or OCR provider traffic."""
import asyncio
import json
import math
import os
import resource
import sys
import time
from types import SimpleNamespace as Row

import httpx
import psycopg
from fastapi import FastAPI, UploadFile, Depends
from app.react_app.bill_cents import balanced_amounts
from app.receipt_upload_guard import ReceiptUploadGuard, UPLOAD_PATH, wait_for_scan_slot


async def run(seconds):
    host = os.environ["PGHOST"]
    if not host.startswith("/tmp/") or os.getenv("CI") != "true":
        raise RuntimeError("Requires ephemeral local CI database")
    db = await psycopg.AsyncConnection.connect(host=host, dbname="rehearsal", autocommit=True)
    await db.execute("CREATE TABLE scans(id text PRIMARY KEY, actor integer, amount integer, a integer,b integer, CHECK(amount=a+b))")
    await db.execute("CREATE INDEX scans_user ON scans(actor)")
    api = FastAPI()
    api.add_middleware(ReceiptUploadGuard, maximum=8)
    api.state.receipt_scan_slots = asyncio.Semaphore(1)
    payload = b"x"*262144
    timings = {"scan": [], "history": []}
    accepted = set()
    refused = 0

    @api.post(UPLOAD_PATH, dependencies=[Depends(wait_for_scan_slot)])
    async def upload(actor: int, key: str, file: UploadFile):
        assert await file.read() == payload
        await asyncio.sleep(.15)
        parts = balanced_amounts([Row(id=1,total_price="521.17",quantity=2)],
            [Row(id=i,receipt_item_id=1,participant_id=i,quantity=1,amount="260.58") for i in (1,2)],open_bill=True)
        assert sum(parts.values()) == 52117
        await db.execute("INSERT INTO scans VALUES (%s,%s,52117,%s,%s)",(key, actor, parts[1],parts[2]))
        return {"id":key}

    @api.get("/history")
    async def history(actor:int):
        return await (await db.execute("SELECT id, actor FROM scans WHERE actor=%s ORDER BY id DESC LIMIT 10",(actor,))).fetchall()

    def report():
        print(json.dumps(dict(elapsed=int(time.monotonic()-start),refused=refused,
              peak_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1),
              **{name:dict(count=len(v),p95_ms=round(sorted(v)[math.ceil(len(v)*.95)-1],1) if v else None)
                 for name,v in timings.items()})), flush=True)

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api),base_url="http://fixture") as client:
        start=time.monotonic()
        async def actor(i):
            nonlocal refused
            await asyncio.sleep(i*.4 if seconds>60 else i*.03)
            n=0
            while time.monotonic()-start < seconds:
                t=time.monotonic()
                r=await client.get("/history",params={"actor":i})
                r.raise_for_status()
                assert all(owner==i and key.startswith(f"{i}-") for key,owner in r.json())
                timings["history"].append(1000*(time.monotonic()-t))
                if n%10==0:
                    key=f"{i}-{n}"
                    t=time.monotonic()
                    r=await client.post(UPLOAD_PATH,params={"actor":i,"key":key},files={"file":("test.jpg",payload,"image/jpeg")})
                    if r.status_code==503 and r.headers.get("X-Pruvs-Scan-State")=="not-started":
                        refused+=1
                    else:
                        r.raise_for_status()
                        assert r.json()["id"]==key and key not in accepted
                        accepted.add(key)
                        timings["scan"].append(1000*(time.monotonic()-t))
                n+=1
                await asyncio.sleep(2)
        tasks=[asyncio.create_task(actor(i)) for i in range(50)]
        while not all(t.done() for t in tasks):
            await asyncio.wait(tasks,timeout=60,return_when=asyncio.FIRST_EXCEPTION)
            for task in tasks:
                if task.done():
                    task.result()
            report()
    assert accepted and len(accepted)==(await (await db.execute("SELECT count(*) FROM scans")).fetchone())[0]
    await db.close()
    print("Completed synthetic hour" if seconds==3600 else "Smoke complete",flush=True)


if __name__=="__main__":
    asyncio.run(run(int(sys.argv[1])))
