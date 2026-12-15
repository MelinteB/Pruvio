"""Safe timing and batched SQLAlchemy schema reflection for startup."""
from contextlib import contextmanager
import logging
from time import perf_counter

log = logging.getLogger('pruvs.startup')

@contextmanager
def startup_phase(name):
    start = perf_counter()
    log.warning('phase=%s status=starting', name)
    try:
        yield
    except Exception as exc:
        log.warning('phase=%s status=failed duration_ms=%d error_type=%s', name, round((perf_counter()-start)*1000), type(exc).__name__)
        raise
    else:
        log.warning('phase=%s status=ready duration_ms=%d', name, round((perf_counter()-start)*1000))

def schema_columns(inspector, tables, *, schema='public'):
    names = list(tables)
    if not names:
        return {}
    reflected = inspector.get_multi_columns(schema=schema, filter_names=names)
    result = {}
    for name in names:
        key = (schema, name)
        if key not in reflected:
            raise RuntimeError('Schema reflection missing table: '+name)
        result[name] = {column['name'] for column in reflected[key]}
    return result
