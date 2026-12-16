"""Safe phase timing and batched PostgreSQL schema reflection."""
from contextlib import contextmanager
import logging
from time import perf_counter

@contextmanager
def startup_phase(name):
    log=logging.getLogger('pruvs.startup')
    start=perf_counter()
    log.warning('phase=%s status=starting',name)
    try:yield
    except Exception as exc:
        log.warning('phase=%s status=failed duration_ms=%d error_type=%s',name,round((perf_counter()-start)*1000),type(exc).__name__)
        raise
    else:log.warning('phase=%s status=ready duration_ms=%d',name,round((perf_counter()-start)*1000))

def schema_columns(inspector,tables):
    names=list(tables)
    if not names:return {}
    reflected=inspector.get_multi_columns(schema='public',filter_names=names)
    result={}
    for name in names:
        if ('public',name) not in reflected:
            raise RuntimeError('Required schema table missing: '+name)
        result[name]={column['name'] for column in reflected[('public',name)]}
    return result
