"""Bounded in-process samples. Never store URLs, account identifiers or request bodies."""
from collections import deque
from math import ceil
from threading import Lock
from time import monotonic


class Window:
    def __init__(self, clock=monotonic, limit=4096):
        self.clock=clock
        self.lock=Lock()
        self.samples={key:deque(maxlen=limit) for key in ('api','uploads')}
        self.started=clock()

    def record(self, path, status, duration_ms, rejected=False):
        if not path.startswith('/api/v1/') or path=='/api/v1/admin/service-window':
            return
        group='uploads' if path.rstrip('/')=='/api/v1/receipts/upload' else 'api'
        with self.lock:
            self.samples[group].append((self.clock(),status,round(duration_ms),bool(rejected)))

    def snapshot(self):
        with self.lock:
            now=self.clock()
            groups={key:list(rows) for key,rows in self.samples.items()}
        result={'seconds':min(900,int(now-self.started)), 'limit':self.samples['api'].maxlen}
        for key,rows in groups.items():
            fresh=[entry for entry in rows if now-entry[0]<900]
            times=sorted(duration for _,code,duration,_ in fresh if 200<=code<300)
            result[key]=dict(requests=len(fresh), successes=len(times),
                errors=sum(code>=500 for _,code,_,_ in fresh),
                refused=sum(rejected for _,_,_,rejected in fresh),
                p95_ms=times[ceil(.95*len(times))-1] if times else None)
        return result


window=Window()
