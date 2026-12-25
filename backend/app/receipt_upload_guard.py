"""Bound receipt upload work before multipart spooling, independently of OCR slots."""
import asyncio
import time
from fastapi import HTTPException, Request
from starlette.responses import JSONResponse
from app.reliability import bounded_integer, bounded_seconds, ocr_capacity

UPLOAD_PATH = '/api/v1/receipts/upload'
# 10 MiB file plus multipart fields, review metadata and boundaries.
BODY_LIMIT = 11 * 1024 * 1024
BUSY_HEADERS = {'Retry-After':'10', 'X-Pruvs-Scan-State':'not-started', 'Cache-Control':'no-store'}


class ReceiptUploadGuard:
    def __init__(self, app, maximum=None, timeout=None):
        self.app = app
        self.maximum = maximum or bounded_integer('PRUVS_UPLOAD_SLOTS', 8, 1, 64)
        self.timeout = timeout or bounded_seconds('PRUVS_UPLOAD_SECONDS', 120, 10, 300)
        self.active = 0

    async def __call__(self, scope, receive, send):
        if (scope['type'] != 'http' or scope['method'] != 'POST'
                or scope['path'].rstrip('/') != UPLOAD_PATH):
            return await self.app(scope, receive, send)
        length = dict(scope['headers']).get(b'content-length')
        if length is not None and (not length.isdigit() or len(length)>12 or int(length)>BODY_LIMIT):
            return await JSONResponse({'detail':'Receipt upload too large.'},413)(scope,receive,send)
        # One event loop per ASGI worker. No await between checking and taking a slot.
        if self.active >= self.maximum:
            return await JSONResponse({'detail':'Receipt processing is busy. Please retry shortly.'},
                                      503, headers=BUSY_HEADERS)(scope,receive,send)
        self.active += 1
        deadline = time.monotonic() + self.timeout
        size = 0
        complete = False

        async def limited_receive():
            nonlocal size, complete
            if complete:
                return await receive()
            try:
                message = await asyncio.wait_for(receive(), deadline-time.monotonic())
            except asyncio.TimeoutError:
                raise HTTPException(408, 'Receipt upload timed out.') from None
            if message['type'] == 'http.request':
                size += len(message.get('body',b''))
                if size > BODY_LIMIT:
                    raise HTTPException(413, 'Receipt upload too large.')
                complete = not message.get('more_body',False)
            return message

        try:
            await self.app(scope, limited_receive, send)
        finally:
            self.active -= 1


async def wait_for_scan_slot(request: Request):
    """Wait after multipart parsing but before opening an authenticated DB session.

    The outer guard bounds the number of waiting files. The existing synchronous
    admission gate still protects callers outside this route.
    """
    state = request.app.state
    if not hasattr(state, 'receipt_scan_slots'):
        state.receipt_scan_slots = asyncio.Semaphore(ocr_capacity.maximum)
    slots = state.receipt_scan_slots
    delay = bounded_seconds('PRUVS_SCAN_WAIT_SECONDS', 12, 0.1, 30)
    try:
        await asyncio.wait_for(slots.acquire(), delay)
    except asyncio.TimeoutError:
        raise HTTPException(503, 'Receipt processing is busy. Please retry shortly.',
                            headers=BUSY_HEADERS) from None
    try:
        if await request.is_disconnected():
            raise HTTPException(408, 'Upload connection closed.')
        yield
    finally:
        slots.release()
