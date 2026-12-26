import asyncio
import pytest
from fastapi import FastAPI, UploadFile
from starlette.responses import Response
from app.receipt_upload_guard import ReceiptUploadGuard, UPLOAD_PATH, BODY_LIMIT


async def call(app, body=b'', path=UPLOAD_PATH, headers=(), source=None):
    messages=[]
    async def receive():
        return dict(type='http.request',body=body)
    async def send(message):
        messages.append(message)
    await app(dict(type='http',http_version='1.1',path=path,method='POST',scheme='http',
                   headers=list(headers),query_string=b'',root_path=''),source or receive,send)
    return messages[0]


def test_burst_and_cancellation():
    async def run():
        release=asyncio.Event()
        async def service(scope, receive, send):
            if scope['path']==UPLOAD_PATH:
                await release.wait()
            await Response(status_code=200)(scope,receive,send)
        guard=ReceiptUploadGuard(service,maximum=8)
        active=[asyncio.create_task(call(guard)) for _ in range(8)]
        await asyncio.sleep(0)
        async def unread():
            raise AssertionError('overload must reject before reading multipart data')
        rejected=await asyncio.gather(*(call(guard,source=unread) for _ in range(992)))
        assert all(m['status']==503 and dict(m['headers'])[b'x-pruvs-scan-state']==b'not-started'
                   and dict(m['headers'])[b'retry-after']==b'10' for m in rejected)
        assert (await call(guard,path='/api/v1/other'))['status']==200
        active[0].cancel()
        release.set()
        await asyncio.gather(*active,return_exceptions=True)
        assert guard.active==0 and (await call(guard))['status']==200
    asyncio.run(run())


def test_parser_and_limits():
    async def run():
        api=FastAPI()
        saved=[]
        @api.post(UPLOAD_PATH)
        async def scan(file:UploadFile):
            saved.append(await file.read())
            return {}
        api.add_middleware(ReceiptUploadGuard,maximum=1,timeout=.1)
        headers=[(b'content-type',b'multipart/form-data; boundary=example')]
        body=b'--example\r\nContent-Disposition: form-data; name="file"; filename="a.jpg"\r\n\r\npicture\r\n--example--\r\n'
        async def slow():
            await asyncio.sleep(1)
        assert (await call(api,headers=headers,source=slow))['status']==408
        assert (await call(api,headers=headers+[(b'content-length',str(BODY_LIMIT+1).encode())]))['status']==413
        chunks=iter([body[:75],b'x'*BODY_LIMIT])
        async def chunked():
            return dict(type='http.request',body=next(chunks),more_body=True)
        assert (await call(api,headers=headers,source=chunked))['status']==413
        assert (await call(api,body,headers=headers))['status']==200
        assert saved==[b'picture']
    asyncio.run(run())


def test_wait_is_bounded_and_precedes_processing(monkeypatch):
    from app.receipt_upload_guard import wait_for_scan_slot
    from fastapi import Depends
    monkeypatch.setenv('PRUVS_SCAN_WAIT_SECONDS','0.1')
    async def run():
        api=FastAPI()
        slots=api.state.receipt_scan_slots=asyncio.Semaphore(1)
        processed=[]
        @api.post(UPLOAD_PATH, dependencies=[Depends(wait_for_scan_slot)])
        async def scan():
            processed.append(1)
            return {}
        async def connected():
            await asyncio.sleep(10)
        await slots.acquire()
        rejected=await call(api,source=connected)
        assert rejected['status']==503 and not processed
        assert dict(rejected['headers'])[b'x-pruvs-scan-state']==b'not-started'
        waiting=asyncio.create_task(call(api,source=connected))
        await asyncio.sleep(.01)
        assert not processed
        slots.release()
        assert (await waiting)['status']==200
        assert processed==[1] and not slots.locked()
        async def disconnected():
            return {'type':'http.disconnect'}
        assert (await call(api,source=disconnected))['status']==408
        assert processed==[1] and not slots.locked()
    asyncio.run(run())


def test_cancel_waiter_does_not_consume_a_scan_permit():
    from app.receipt_upload_guard import wait_for_scan_slot
    from fastapi import Depends

    async def run():
        api = FastAPI()
        slots = api.state.receipt_scan_slots = asyncio.Semaphore(1)
        processed = []

        @api.post(UPLOAD_PATH, dependencies=[Depends(wait_for_scan_slot)])
        async def scan():
            processed.append(True)
            return {}

        async def connected():
            await asyncio.sleep(10)

        await slots.acquire()
        waiter = asyncio.create_task(call(api, source=connected))
        await asyncio.sleep(0.02)
        waiter.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiter
        assert not processed and slots.locked()
        slots.release()
        assert (await call(api, source=connected))['status'] == 200
        assert processed == [True]
        await slots.acquire()
        assert slots.locked()
        slots.release()

    asyncio.run(run())
