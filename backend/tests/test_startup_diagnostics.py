from types import SimpleNamespace
import pytest
from app.startup_diagnostics import schema_columns, startup_phase

def test_batched_reflection():
    class Inspector:
        def get_multi_columns(self, **kw):
            assert kw == {'schema':'public','filter_names':['a','b']}
            return {('public','a'):[{'name':'id'}],('public','b'):[{'name':'value'}]}
    assert schema_columns(Inspector(),{'a':None,'b':None}) == {'a':{'id'},'b':{'value'}}

def test_reflection_missing_fails_closed():
    inspector=SimpleNamespace(get_multi_columns=lambda **kw:{})
    with pytest.raises(RuntimeError,match='missing table'):
        schema_columns(inspector,{'a':None})

def test_phase_preserves_failure(caplog):
    with pytest.raises(ValueError):
        with startup_phase('example'):
            raise ValueError('private detail')
    assert 'status=failed' in caplog.text
    assert 'private detail' not in caplog.text
