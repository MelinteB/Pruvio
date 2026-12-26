"""Run python -m scripts.receipt_capacity_smoke from backend. Offline only."""
import asyncio
import time
from fastapi import FastAPI, UploadFile, Depends
import httpx
from app.receipt_upload_guard import ReceiptUploadGuard, UPLOAD_PATH, wait_for_scan_slot
from app.service_window import Window


async def run():
    api=FastAPI()
    api.add_middleware(ReceiptUploadGuard,maximum=8)
    api.state.receipt_scan_slots=asyncio.Semaphore(1)
    seen=set()
    @api.post(UPLOAD_PATH,dependencies=[Depends(wait_for_scan_slot)])
    async def upload(file:UploadFile):
        assert file.filename not in seen
        seen.add(file.filename)
        await asyncio.sleep(.075)
        return {'size':len(await file.read())}

    @api.get('/api/v1/ping')
    async def ping():
        return {'ok':True}

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api),base_url='http://test') as client:
        for count in (1,4,8,16):
            seen.clear()
            window=Window()
            async def submit(i):
                t=time.monotonic()
                r=await client.post(UPLOAD_PATH,files={'file':(f'{i}.jpg',b'x'*131072,'image/jpeg')})
                rejected=r.headers.get('X-Pruvs-Scan-State')=='not-started'
                assert (r.status_code==503 and rejected) or (r.status_code==200 and r.json()['size']==131072)
                window.record(UPLOAD_PATH,r.status_code,1000*(time.monotonic()-t),rejected)
                return r.status_code
            tasks=[asyncio.create_task(submit(i)) for i in range(count)]
            await asyncio.sleep(.01)
            assert (await client.get('/api/v1/ping')).status_code==200
            statuses=await asyncio.gather(*tasks)
            assert len(seen)==statuses.count(200)==min(8,count)
            print(count,window.snapshot()['uploads'])
            for i,status in enumerate(statuses):
                if status==503:
                    assert await submit(i)==200
            assert len(seen)==count


if __name__=='__main__':
    asyncio.run(run())
