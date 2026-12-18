import pytest
from app.services.native_push import clean,enabled

def test_transport_configuration_is_opt_in(monkeypatch):
    monkeypatch.setenv('PRUVS_NATIVE_PUSH_ENABLED','false')
    import json
    monkeypatch.setenv('PUBLIC_BASE_URL','https://pruvs.io')
    monkeypatch.setenv('PRUVS_FCM_SERVICE_ACCOUNT_JSON',json.dumps({'type':'service_account','project_id':'pruvs-production','client_email':'fixture@example.iam.gserviceaccount.com','private_key':'-----BEGIN PRIVATE KEY-----\nfixture'}))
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

def test_web_and_native_subscription_shapes_remain_distinct():
    from types import SimpleNamespace
    from app.services.push_service import device_transport
    import json
    for platform,token in [('android','a'*64),('ios','ab'*32)]:
        row=SimpleNamespace(subscription=json.dumps(clean(platform,token,'io.pruvs.core')))
        assert device_transport(row)==platform
    assert device_transport(SimpleNamespace(subscription=json.dumps({'endpoint':'https://fcm.googleapis.com/fcm/send/fixture'})))=='web'

def test_state_filters_transport_without_exposing_other_devices(monkeypatch):
    from app.api import push_notifications as api
    from app.services import push_service
    from types import SimpleNamespace
    from unittest.mock import Mock
    from fastapi import Response
    import json
    db=Mock()
    devices=[SimpleNamespace(id='web',label='Web',active=True,subscription='{}',grant_hash='g',confirmed_at=None),
             SimpleNamespace(id='native',label='Android',active=True,subscription=json.dumps(clean('android','a'*64,'io.pruvs.core')),grant_hash='g',confirmed_at=None)]
    db.query.return_value.filter_by.return_value.order_by.return_value.limit.return_value.all.side_effect=[devices,[]]
    monkeypatch.setattr(push_service,'preferences',lambda *args:SimpleNamespace(push_enabled=True,email_enabled=False,receipts=True,bills=True,reminders=True))
    result=api.state(Response(),SimpleNamespace(user_id=1,token_hash='g'),db,'android')
    assert [row['id'] for row in result['devices']]==['native']
    assert result['devices'][0]['transport']=='android'
    assert 'subscription' not in result['devices'][0]

def test_invalid_or_cross_environment_fcm_configuration_is_not_enabled(monkeypatch):
    import json
    from app.api.push_notifications import capabilities
    from fastapi import Response
    monkeypatch.setenv('PRUVS_NATIVE_PUSH_ENABLED','true')
    monkeypatch.setenv('PUBLIC_BASE_URL','https://pruvs.io')
    for raw in ('not-json',json.dumps({'type':'service_account','project_id':'pruvs-staging','client_email':'fixture@example.iam.gserviceaccount.com','private_key':'-----BEGIN PRIVATE KEY-----\nfixture'})):
        monkeypatch.setenv('PRUVS_FCM_SERVICE_ACCOUNT_JSON',raw)
        assert not enabled('android')
    assert capabilities(Response())['native_enabled']['android'] is False
