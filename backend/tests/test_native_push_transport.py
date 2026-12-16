import pytest
from app.services.native_push import clean,enabled

def test_transport_configuration_is_opt_in(monkeypatch):
    monkeypatch.setenv('PRUVS_NATIVE_PUSH_ENABLED','false')
    monkeypatch.setenv('PRUVS_FCM_SERVICE_ACCOUNT_JSON','fixture')
    assert not enabled('android')
    monkeypatch.setenv('PRUVS_NATIVE_PUSH_ENABLED','true')
    assert enabled('android')
    assert not enabled('web')

def test_validate_native_tokens_and_bundle():
    assert clean('android','a'*64,'io.pruvs.core')['transport']=='android'
    assert clean('ios','AB'*32,'io.pruvs.core.qa')['token']=='ab'*32
    for args in [('android','https://evil.invalid/x','io.pruvs.core'),('ios','invalid','io.pruvs.core'),('android','a'*64,'other.app')]:
        with pytest.raises(ValueError):clean(*args)
