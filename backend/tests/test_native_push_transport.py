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

def test_native_worker_routing_without_web_push(monkeypatch):
    from types import SimpleNamespace
    from app.react_app import push_worker
    from app.services import native_push
    from unittest.mock import Mock
    import json
    native=Mock(return_value=200)
    monkeypatch.setattr(native_push,'send',native)
    device=SimpleNamespace(subscription=json.dumps(clean('android','a'*64,'io.pruvs.core')))
    payload={'title':'New message','body':'A participant sent a message','tag':'event','url':'/notifications/open/event'}
    assert push_worker.send_push(device,payload)==200
    assert native.call_args.args[1]==payload

def test_missing_credentials_never_contact_provider(monkeypatch):
    from app.services import native_push
    from unittest.mock import Mock
    monkeypatch.setenv('PRUVS_NATIVE_PUSH_ENABLED','false')
    client=Mock()
    monkeypatch.setattr(native_push.httpx,'Client',client)
    assert native_push.send(clean('android','a'*64,'io.pruvs.core'),{'url':'/notifications/open/event','tag':'event'})==503
    client.assert_not_called()
