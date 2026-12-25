import pytest
from fastapi import HTTPException, Request
from app.react_app.session_scope import verify_read_account


def request(path, expected, method='GET'):
    headers = [] if expected is None else [(b'x-pruvs-user', expected.encode())]
    return Request(dict(type='http', method=method, path=path, headers=headers,
                        scheme='https', server=('test.invalid',443), query_string=b''))


@pytest.mark.parametrize('path', ['/api/v1/history','/api/v1/receipts/12','/api/v1/commerce/status','/api/v1/admin/records'])
@pytest.mark.parametrize('expected', ['7', '', 'guest'])
@pytest.mark.parametrize('method', ['GET','HEAD'])
def test_stale_client_cannot_render_a_different_session(path, expected, method):
    with pytest.raises(HTTPException) as exc:
        verify_read_account(request(path, expected, method), 5)
    assert exc.value.status_code == 409


def test_discovery_and_compatible_reads():
    verify_read_account(request('/api/v1/me', '7'), 5)
    verify_read_account(request('/api/v1/history', '5'), 5)
    verify_read_account(request('/api/v1/receipts/12/original', None), 5)
