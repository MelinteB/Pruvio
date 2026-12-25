"""Detect stale browser tabs after cookie authentication, never select users by header."""
from fastapi import HTTPException, Request


def verify_read_account(request: Request, authenticated_id: int) -> None:
    # Browser links, file downloads and older clients may omit the header.
    # /me must discover the current session even if the previous identity differs.
    expected = request.headers.get('X-Pruvs-User')
    if expected is None or request.url.path == '/api/v1/me':
        return
    if expected != str(authenticated_id):
        raise HTTPException(409, 'Account changed in another tab. Reload this page.')
