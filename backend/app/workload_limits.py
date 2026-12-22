"""Small bounded pools for blocking providers on the single-instance deployment."""
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore
from time import monotonic
import logging
from fastapi import HTTPException

log=logging.getLogger('pruvs.workloads')


class Lane:
    def __init__(self,name):
        self.name=name
        self.slot=BoundedSemaphore(1)
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix=name)

    def call(self,fn,*args,**kwargs):
        if not self.slot.acquire(blocking=False):
            log.warning('capacity_reached workload=%s',self.name)
            raise HTTPException(503,'Processing is busy. Please retry shortly.',headers={'Retry-After':'10'})
        start=monotonic()
        try:
            return self.pool.submit(fn,*args,**kwargs).result()
        finally:
            self.slot.release()
            duration=monotonic()-start
            if duration>15:
                log.warning('slow_provider workload=%s duration_ms=%d',self.name,int(duration*1000))


ocr=Lane('ocr')
campaign=Lane('campaign-ai')
