"""Staging-only Core social identity foundation.

Supported authorization methods:
- Google / Yahoo / Apple: verified OIDC identity; sign-up uses verified email.
- Facebook: OAuth subject. Link to an already authenticated Pruvs account.
- TikTok: Login Kit open_id. Link to an already authenticated Pruvs account.
- Instagram: API with Instagram Login for professional accounts only; link-only.

No provider tokens are stored. Existing account linking requires a separate
Pruvs email OTP bound to the OAuth identity and the existing verified account. State and signup tickets are HMAC signed and bound to an HttpOnly cookie.
Disable globally until provider compliance, staging verification and legal review.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import time
from datetime import datetime, timedelta
from urllib.parse import quote, urlencode, urlparse

import httpx
import jwt
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, inspect
from sqlalchemy.exc import IntegrityError

from app.db.database import get_db
from app.legal_content import TERMS_VERSION, PRIVACY_VERSION
from app.models.react_session import ReactChallenge, ReactSession
from app.models.social_identity import SocialAccount
from app.models.user import User
from app.react_app.auth import (
    COOKIE, CSRF_COOKIE, current, digest, issue, limit, revoke, secure,
)
from app.services.onboarding_otp_service import verify_registration_email
from app.services.phone_numbers import normalize_signup_phone
from app.services.username_service import derive_available_username, check_username_available
from app.usernames import username_key

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/auth/social", tags=["Social sign-in"])
STATE_COOKIE = "pruvs_social_flow"
FLOW_PREFIX = STATE_COOKIE + "_"
FLOW_TTL = 600
MAX_FLOW_COOKIES = 4
APPLE_BRIDGE_COOKIE = "pruvs_apple_oauth_bridge"
SIGNUP_COOKIE = "pruvs_social_pending"
COOKIE_PATH = "/api/v1/auth/social"
PROVIDERS = ("google", "linkedin", "yahoo", "facebook", "instagram", "tiktok", "apple")
CONSUMER_PROVIDERS = ("google", "linkedin", "yahoo", "facebook", "instagram", "tiktok")
LINK_ONLY = frozenset(("facebook", "instagram", "tiktok"))
AUTHORIZE = {
    "google": "https://accounts.google.com/o/oauth2/v2/auth",
    "linkedin": "https://www.linkedin.com/oauth/v2/authorization",
    "apple": "https://appleid.apple.com/auth/authorize",
    "yahoo": "https://api.login.yahoo.com/oauth2/request_auth",
    "facebook": "https://www.facebook.com/v24.0/dialog/oauth",
    "instagram": "https://www.instagram.com/oauth/authorize",
    "tiktok": "https://www.tiktok.com/v2/auth/authorize/",
}
TOKEN = {
    "google": "https://oauth2.googleapis.com/token",
    "linkedin": "https://www.linkedin.com/oauth/v2/accessToken",
    "apple": "https://appleid.apple.com/auth/token",
    "yahoo": "https://api.login.yahoo.com/oauth2/get_token",
    "facebook": "https://graph.facebook.com/v24.0/oauth/access_token",
    "instagram": "https://api.instagram.com/oauth/access_token",
    "tiktok": "https://open.tiktokapis.com/v2/oauth/token/",
}
SCOPES = {
    "google": "openid email profile",
    "linkedin": "openid profile email",
    "apple": "name email",
    "yahoo": "openid email profile",
    "facebook": "public_profile,email",
    "instagram": "instagram_business_basic",
    "tiktok": "user.info.basic",
}
JWKS = {
    "google": "https://www.googleapis.com/oauth2/v3/certs",
    "linkedin": "https://www.linkedin.com/oauth/openid/jwks",
    "apple": "https://appleid.apple.com/auth/keys",
    "yahoo": "https://api.login.yahoo.com/openid/v1/certs",
}
ISSUER = {
    "google": ("https://accounts.google.com", "accounts.google.com"),
    # Live discovery and the provider documentation publish these exact issuers.
    "linkedin": ("https://www.linkedin.com/oauth", "https://www.linkedin.com"),
    "apple": ("https://appleid.apple.com",),
    "yahoo": ("https://api.login.yahoo.com",),
}


class CompleteEmailSignup(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    code: str = Field(min_length=6, max_length=6)
    challenge_id: str = Field(min_length=1, max_length=128)


class ExistingLinkStart(BaseModel):
    email: str = Field(default="", max_length=255)


class ExistingLinkVerify(ExistingLinkStart):
    challenge_id: str = Field(min_length=1, max_length=128)
    code: str = Field(min_length=6, max_length=6)


class CompleteSignup(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    username: str | None = Field(default=None, max_length=80)
    phone_number: str = Field(min_length=6, max_length=50)
    phone_country: str = Field(default='RO',min_length=2,max_length=2)
    accepted_terms: bool
    accepted_privacy: bool
    marketing_opt_in: bool = False
    notifications_opt_in: bool = False
    preferred_language: str = Field(default="ro", pattern="^(ro|en)$")


def _state_secret():
    # Preserve the staging-only shared secret for other experimental providers.
    key = os.getenv("PRUVS_SOCIAL_AUTH_STATE_SECRET", "")
    if len(key) >= 32:
        return key.encode("utf-8")
    # Google works with the same three short names as production. Derive a
    # domain-separated signing key; no fourth Google env variable is required.
    secret = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    if secret:
        return hmac.new(secret.encode("utf-8"),
                        b"pruvs/google/oauth-state/v1", hashlib.sha256).digest()
    for provider in CONSUMER_PROVIDERS:
        candidate = os.getenv(provider.upper() + "_CLIENT_SECRET", "").strip()
        if candidate:
            return hmac.new(candidate.encode("utf-8"), b"pruvs/social/oauth-state/v2", hashlib.sha256).digest()
    raise HTTPException(503, "Social authentication is not configured")


def _globally_enabled():
    return os.getenv("PRUVS_SOCIAL_LOGIN_ENABLED", "false").lower() == "true"


def _client(provider):
    if provider not in PROVIDERS:
        raise HTTPException(404, "Provider not supported")
    prefix = provider.upper()
    id_key = prefix + ("_CLIENT_KEY" if provider == "tiktok" else "_CLIENT_ID")
    return (os.getenv(id_key, "").strip(),
            os.getenv(prefix + "_CLIENT_SECRET", "").strip(),
            os.getenv(prefix + "_ENABLED", "false").strip().lower() == "true")


def _configured(provider):
    if provider not in CONSUMER_PROVIDERS:
        return False
    client_id, secret, enabled = _client(provider)
    return bool(enabled and client_id and secret)


def _social_enabled():
    return any(_configured(p) for p in CONSUMER_PROVIDERS)


def _ensure_provider(provider):
    if not _configured(provider):
        raise HTTPException(503, "This social sign-in provider is unavailable")

def _schema_ready(db):
    if not inspect(db.get_bind()).has_table(SocialAccount.__tablename__):
        raise HTTPException(503, "Social identity database migration is not applied")


def _has_live_pruvs_session(request: Request, db) -> bool:
    """Only an active authenticated Pruvs session blocks new social registration.

    A stale, revoked or expired session cookie is not a signed-in user. Requiring
    the browser to manually clear such cookies incorrectly rejects new Google users.
    """
    raw_token = request.cookies.get(COOKIE, "")
    if not raw_token:
        return False
    session = db.get(ReactSession, digest(raw_token))
    if not session or session.expires_at <= datetime.utcnow():
        return False
    user = db.get(User, session.user_id, populate_existing=True)
    return bool(user and user.status == "active")


def _origin():
    raw = os.getenv("PUBLIC_BASE_URL", "https://pruvs.io").strip().rstrip("/")
    parsed = urlparse(raw)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment:
        raise HTTPException(503, "Social sign-in requires an exact HTTPS public origin")
    return raw


def _redirect_uri(provider):
    return _origin() + "/api/v1/auth/social/" + provider + "/callback"


def _internal_next(value):
    return value if value and value.startswith("/") and not value.startswith("//") and "\\" not in value and not any(ord(ch)<32 for ch in value) else "/"


def _b64(raw: bytes):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _seal(body: dict):
    raw = _b64(json.dumps(body, separators=(",", ":"), sort_keys=True).encode())
    mac = _b64(hmac.new(_state_secret(), raw.encode(), hashlib.sha256).digest())
    return raw + "." + mac


def _unseal(raw: str, *, max_age: int):
    try:
        part, signature = raw.split(".", 1)
        correct = _b64(hmac.new(_state_secret(), part.encode(), hashlib.sha256).digest())
        if not secrets.compare_digest(correct, signature):
            raise ValueError("invalid signature")
        data = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
        age = int(time.time()) - int(data["iat"])
        if age < -30 or age > max_age:
            raise ValueError("expired")
        return data
    except (ValueError, KeyError, TypeError, OverflowError, UnicodeDecodeError, binascii.Error):
        raise HTTPException(400, "Social authentication session expired. Start again.") from None


def _clear(response, cookie):
    response.delete_cookie(cookie, path=COOKIE_PATH, secure=secure(), samesite="lax", httponly=True)


def _cookie(response, name, value, seconds, *, apple_post=False):
    # Apple's cross-site form POST needs SameSite=None for the transient state
    # cookie only; the primary login session remains SameSite=Lax.
    response.set_cookie(name, value, max_age=seconds, httponly=True,
                        secure=True if apple_post else secure(),
                        samesite="none" if apple_post else "lax", path=COOKIE_PATH)


def _flow_cookie_name(state):
    if not isinstance(state,str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}",state):
        return None
    return FLOW_PREFIX + state


def _read_callback_flow(request, provider, state):
    name = _flow_cookie_name(state)
    if not name:
        raise HTTPException(400,"Social login state mismatch")
    # Legacy cookie is accepted only for an already-started pre-upgrade flow;
    # all new attempts have a separate, signed, HttpOnly cookie.
    cookie = name if name in request.cookies else STATE_COOKIE
    flow = _unseal(request.cookies.get(cookie,""), max_age=FLOW_TTL)
    if flow.get("provider") != provider or not secrets.compare_digest(
        str(flow.get("state","")),state
    ):
        raise HTTPException(400,"Social login state mismatch")
    return flow,cookie


def _callback_problem(request, provider, duplicate=False):
    # Never infer the account or next destination from an unverified state.
    # No provider code, state, cookie or raw exception is rendered or logged.
    ro = request.headers.get("accept-language","").lower().startswith("ro")
    title = ("Autentificare în curs sau deja finalizată" if ro else "Sign-in already processing or completed") if duplicate else ("Sesiunea de autentificare nu mai este validă" if ro else "Sign-in session is no longer valid")
    message = ("Revino în aplicația Pruvs. Dacă nu ești autentificat, încearcă din nou din aplicație." if ro else "Return to the Pruvs app. If you are not signed in, start again from the app.")
    web = "Continuă pe web" if ro else "Continue on the web"
    page = '<!doctype html><html lang="'+("ro" if ro else "en")+'"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Pruvs</title><body style="margin:0;background:#0c1628;color:#eef4ff;font:16px system-ui"><main style="max-width:480px;margin:12vh auto;padding:24px"><p style="color:#9fc6ff;font-weight:700">Pruvs</p><h1 style="font-size:24px">'+title+'</h1><p>'+message+'</p><p><a style="color:#9fc6ff" href="/login">'+web+'</a></p></main></body></html>'
    logger.info("social_callback_not_redeemed provider=%s reason=%s",provider,"duplicate" if duplicate else "invalid_or_expired_flow")
    return HTMLResponse(page,status_code=409 if duplicate else 400,headers={"Cache-Control":"no-store","Referrer-Policy":"no-referrer","X-Content-Type-Options":"nosniff","Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"})


def _claim_callback(db, provider, state):
    # Atomic unique insert shared by all backend workers. A callback is one-use,
    # including when the provider rejects the token exchange. Retry means a NEW flow.
    now = datetime.utcnow()
    db.query(ReactChallenge).filter(ReactChallenge.purpose=="social-callback",
                                    ReactChallenge.expires_at<=now).delete(synchronize_session=False)
    key = digest("social-callback-v1:"+provider+":"+state)
    db.add(ReactChallenge(id=key,purpose="social-callback",challenge="claimed",
                          binding_hash=key,expires_at=now+timedelta(minutes=15)))
    try:
        db.commit()
        return True
    except IntegrityError:
        db.rollback()
        return False


def _apple_client_secret(client_id: str) -> str:
    encoded = os.getenv("PRUVS_SOCIAL_APPLE_PRIVATE_KEY_BASE64", "")
    team_id = os.getenv("PRUVS_SOCIAL_APPLE_TEAM_ID", "")
    key_id = os.getenv("PRUVS_SOCIAL_APPLE_KEY_ID", "")
    if not encoded or not team_id or not key_id:
        raise HTTPException(503, "Apple sign-in is not configured")
    try:
        private_key = base64.b64decode(encoded, validate=True).decode("utf-8")
        now = int(time.time())
        return jwt.encode({"iss":team_id, "iat":now, "exp":now+86400*7,
                           "aud":"https://appleid.apple.com", "sub":client_id},
                          private_key, algorithm="ES256", headers={"kid":key_id})
    except (ValueError, TypeError, UnicodeDecodeError, binascii.Error, jwt.PyJWTError):
        raise HTTPException(503, "Apple private-key configuration is invalid") from None


class OAuthCodeRejected(Exception):
    """Internal signal: Google rejected a one-time OAuth authorization code."""


# Log only fixed endpoint labels and allowlisted error identifiers. Provider
# descriptions, request URLs, codes, credentials, tokens and payloads are private.
_SAFE_PROVIDER_ERRORS = frozenset({
    "invalid_client", "invalid_grant", "invalid_request", "invalid_scope",
    "unauthorized_client", "access_denied", "unsupported_grant_type",
    "unsupported_response_type", "server_error", "temporarily_unavailable",
    "redirect_uri_mismatch", "invalid_token", "insufficient_scope",
    "scope_not_authorized", "rate_limit_exceeded", "invalid_authorization_code",
    "invalid_input", "invalid_client_secret", "invalid_client_id", "internal_error",
    "invalid_redirect_uri", "invalid_credentials", "invalid_access_token",
    "access_token_invalid", "scope_not_authorized", "rate_limit_exceeded",
})


def _endpoint_label(url):
    for provider, endpoint in TOKEN.items():
        if url == endpoint:
            return provider + ":token"
    return {
        "https://api.linkedin.com/v2/userinfo": "linkedin:userinfo",
        "https://api.login.yahoo.com/openid/v1/userinfo": "yahoo:userinfo",
        "https://graph.facebook.com/v24.0/debug_token": "facebook:debug_token",
        "https://graph.facebook.com/v24.0/me": "facebook:userinfo",
        "https://open.tiktokapis.com/v2/user/info/": "tiktok:userinfo",
    }.get(url, "unknown")


def _provider_error(payload):
    if not isinstance(payload, dict):
        return None
    raw = payload.get("error")
    if isinstance(raw, dict):
        raw = raw.get("code") or raw.get("type")
    if raw is None or raw == "" or raw == 0 or raw == "0" or raw == "ok":
        return None
    if isinstance(raw, str) and raw.lower() in _SAFE_PROVIDER_ERRORS:
        return raw.lower()
    if type(raw) is int and 0 < raw <= 999999:
        return str(raw)
    return "unclassified_provider_error"


def _fetch(url, *, method="GET", params=None, data=None, headers=None, auth=None):
    endpoint = _endpoint_label(url)
    try:
        with httpx.Client(timeout=8, follow_redirects=False) as client:
            r = client.request(method, url, params=params, data=data, headers=headers, auth=auth)
    except httpx.HTTPError as exc:
        logger.warning("social_oauth_request_failed endpoint=%s reason=%s", endpoint,
                       "timeout" if isinstance(exc, httpx.TimeoutException) else "transport_error")
        raise HTTPException(502, "Social provider verification is temporarily unavailable") from None

    payload = None
    reason = None
    if len(r.content) > 65536:
        reason = "response_too_large"
    else:
        try:
            payload = r.json()
        except ValueError:
            reason = "invalid_json"
    provider_error = _provider_error(payload)
    if method == "POST" and url == TOKEN["google"] and r.status_code == 400 and provider_error == "invalid_grant":
        logger.info("social_oauth_code_rejected endpoint=google:token status=400 reason=invalid_grant")
        raise OAuthCodeRejected()
    if not 200 <= r.status_code < 300 or reason or not isinstance(payload, dict) or provider_error:
        logger.warning("social_oauth_request_failed endpoint=%s status=%s reason=%s",
                       endpoint, r.status_code,
                       provider_error or reason or ("http_error" if not 200 <= r.status_code < 300 else "invalid_response"))
        raise HTTPException(502, "Social provider verification is temporarily unavailable") from None
    return payload


def _oidc_identity(provider, tokens, client_id, nonce):
    raw = tokens.get("id_token")
    if not isinstance(raw, str) or not raw or len(raw) > 12000:
        logger.warning("social_oidc_failed provider=%s reason=missing_or_invalid_id_token", provider)
        raise HTTPException(502, "Identity provider did not return an ID token")
    try:
        jwks = jwt.PyJWKClient(JWKS[provider])
        signing_key = jwks.get_signing_key_from_jwt(raw)
        # Allow only provider-published asymmetric signing algorithms.
        algorithms = ["ES256", "RS256"] if provider == "yahoo" else ["RS256"]
        claims = jwt.decode(raw, signing_key.key, algorithms=algorithms,
                            issuer=list(ISSUER[provider]), audience=client_id,
                            options={"require": ["iss", "aud", "sub", "exp", "iat"]},
                            leeway=30)
    except (jwt.PyJWTError, ValueError, TypeError, jwt.PyJWKClientError, OSError) as exc:
        # Only fixed reason labels are logged, never token contents or exception messages.
        reason = "jwt_verification_failed"
        for error_type, label in ((jwt.InvalidIssuerError, "issuer"),
                                  (jwt.InvalidAudienceError, "audience"),
                                  (jwt.InvalidAlgorithmError, "algorithm"),
                                  (jwt.InvalidSignatureError, "signature"),
                                  (jwt.ExpiredSignatureError, "expired"),
                                  (jwt.MissingRequiredClaimError, "missing_claim"),
                                  (jwt.PyJWKClientError, "jwks")):
            if isinstance(exc, error_type):
                reason = label
                break
        logger.warning("social_oidc_failed provider=%s reason=%s", provider, reason)
        raise HTTPException(502, "Identity provider token verification failed") from None
    actual_nonce = claims.get("nonce")
    # LinkedIn confidential authorization-code flow does not reliably return nonce.
    # Omit nonce only for this provider; a supplied nonce must still match.
    if not (provider == "linkedin" and actual_nonce is None) and (not isinstance(actual_nonce, str) or not secrets.compare_digest(actual_nonce, nonce)):
        logger.warning("social_oidc_failed provider=%s reason=%s", provider,
                       "nonce_missing" if actual_nonce is None else "nonce_mismatch")
        raise HTTPException(502, "Identity provider token verification failed")
    subject = str(claims.get("sub", ""))
    if not subject or len(subject) > 255:
        logger.warning("social_oidc_failed provider=%s reason=invalid_subject", provider)
        raise HTTPException(502, "Identity provider subject is invalid")
    return {"subject": subject, "name": str(claims.get("name") or "")[:255],
            "email": str(claims.get("email") or "").lower()[:255],
            "verified": claims.get("email_verified") is True or claims.get("email_verified") == "true"}


def _oauth_identity(provider, code, client_id, secret, redirect_uri, flow):
    data = {"code": code, "redirect_uri": redirect_uri, "grant_type": "authorization_code"}
    if provider in ("google", "linkedin", "yahoo", "apple"):
        data.update(client_id=client_id,
                    client_secret=_apple_client_secret(client_id) if provider == "apple" else secret)
        if provider == "google":
            data["code_verifier"] = flow["verifier"]
        if provider == "yahoo":
            # Yahoo documents HTTP Basic authentication for confidential web clients.
            data.pop("client_id")
            data.pop("client_secret")
            tokens = _fetch(TOKEN[provider], method="POST", data=data, auth=(client_id, secret))
        else:
            tokens = _fetch(TOKEN[provider], method="POST", data=data)
        identity = _oidc_identity(provider, tokens, client_id, flow["nonce"])
        # A complete, verified LinkedIn ID token already supplies the identity.
        # Avoid an extra external request unless a profile claim is missing.
        if (provider == "linkedin" and identity["verified"] and
                "@" in identity["email"] and identity["name"]):
            return identity
        if provider in ("linkedin", "yahoo"):
            access = tokens.get("access_token")
            if not isinstance(access, str) or not access:
                raise HTTPException(502, "Identity provider did not return an access token")
            endpoint = ("https://api.linkedin.com/v2/userinfo" if provider == "linkedin"
                        else "https://api.login.yahoo.com/openid/v1/userinfo")
            profile = _fetch(endpoint, headers={"Authorization": "Bearer " + access})
            if str(profile.get("sub") or "") != identity["subject"]:
                logger.warning("social_oidc_failed provider=%s reason=userinfo_subject_mismatch", provider)
                raise HTTPException(502, "Identity provider subject mismatch")
            if profile.get("name"):
                identity["name"] = str(profile["name"])[:255]
            # Trust email only with an explicit verified claim; otherwise use Pruvs OTP.
            email = profile.get("email")
            if isinstance(email, str) and "@" in email and len(email) <= 255:
                identity["email"] = email.strip().lower()
                identity["verified"] = profile.get("email_verified") is True or profile.get("email_verified") == "true"
        if not identity.get("email") or "@" not in identity["email"]:
            identity["verified"] = False
        return identity
    if provider == "facebook":
        tokens = _fetch(TOKEN[provider], params={
            "code": code, "client_id": client_id, "client_secret": secret,
            "redirect_uri": redirect_uri})
        access = str(tokens.get("access_token") or "")
        if not access:
            raise HTTPException(502, "Facebook authorization unsuccessful")
        token_info = _fetch("https://graph.facebook.com/v24.0/debug_token",
            params={"input_token": access}, headers={"Authorization": "Bearer " + client_id + "|" + secret}).get("data")
        if (not isinstance(token_info, dict) or token_info.get("is_valid") is not True
                or str(token_info.get("app_id") or "") != client_id
                or not token_info.get("user_id")):
            raise HTTPException(502, "Facebook token validation failed")
        proof = hmac.new(secret.encode(), access.encode(), hashlib.sha256).hexdigest()
        profile = _fetch("https://graph.facebook.com/v24.0/me",
            params={"fields": "id,name,email", "appsecret_proof": proof},
            headers={"Authorization": "Bearer " + access})
        if str(profile.get("id") or "") != str(token_info["user_id"]):
            raise HTTPException(502, "Facebook identity mismatch")
        return {"subject": str(profile.get("id") or ""), "name": str(profile.get("name") or "")[:255],
                "email": "", "verified": False}
    if provider == "instagram":
        tokens = _fetch(TOKEN[provider], method="POST", data={
            **data, "client_id": client_id, "client_secret": secret})
        # Provider responses may be flat or wrapped in a single data entry.
        # Refuse ambiguous data rather than associating the wrong identity.
        if "data" in tokens:
            entries = tokens.get("data")
            if not isinstance(entries, list) or len(entries) != 1 or tokens.get("user_id") or tokens.get("access_token"):
                raise HTTPException(502, "Unexpected Instagram identity response")
            tokens = entries[0]
            if not isinstance(tokens, dict):
                raise HTTPException(502, "Unexpected Instagram identity response")
        access = tokens.get("access_token")
        subject = str(tokens.get("user_id") or "")
        if not subject or not isinstance(access, str) or not access:
            raise HTTPException(502, "Instagram authorization unsuccessful")
        profile = _fetch("https://graph.instagram.com/v24.0/me",
                         params={"fields": "user_id,username"},
                         headers={"Authorization": "Bearer " + access})
        if str(profile.get("user_id") or "") != subject:
            raise HTTPException(502, "Instagram identity mismatch")
        return {"subject": subject, "name": str(profile.get("username") or "")[:255],
                "email": "", "verified": False}
    if provider == "tiktok":
        tokens = _fetch(TOKEN[provider], method="POST", data={
            **data, "client_key": client_id, "client_secret": secret})
        access = tokens.get("access_token")
        subject = str(tokens.get("open_id") or "")
        if not isinstance(access, str) or not access or not subject:
            raise HTTPException(502, "TikTok token validation failed")
        result = _fetch("https://open.tiktokapis.com/v2/user/info/",
            params={"fields": "open_id,display_name"},
            headers={"Authorization": "Bearer " + access})
        envelope = result.get("data")
        profile = envelope.get("user") if isinstance(envelope, dict) else None
        if not isinstance(profile, dict) or str(profile.get("open_id") or "") != subject:
            raise HTTPException(502, "TikTok identity mismatch")
        return {"subject": subject, "name": str(profile.get("display_name") or "")[:255],
                "email": "", "verified": False}
    raise HTTPException(404, "Provider unavailable")


@router.get("/providers")
def providers(db=Depends(get_db)):
    schema_ready = inspect(db.get_bind()).has_table(SocialAccount.__tablename__) if _social_enabled() else False
    return {"mobile_return": 2, "mobile_provider_return": 3, "native_enrollment": True, "mobile_direct_return": 4, "providers": [{"id": p, "enabled": _configured(p) and schema_ready,
             "signup": True,
             "note": ("Business or Creator Instagram accounts only; Pruvs email OTP required"
                      if p == "instagram" else
                      "Pruvs email OTP required for new accounts" if p in LINK_ONLY else "")}
            for p in CONSUMER_PROVIDERS]}


@router.get("/{provider}/start")
def start(provider: str, request: Request,
          mode: str = Query("login", pattern="^(login|link)$"),
          next: str = "/", db=Depends(get_db), mobile_direct: bool = False, mobile_auth_tab: bool = False, native_enrollment: bool = False):
    _ensure_provider(provider)
    _schema_ready(db)
    limit(db, request, "social-start", 25)
    link_uid = None
    login_bind = ""
    if mode == "link":
        user, _session = current(request, db)
        link_uid = user.id
        login_bind = digest(request.cookies.get(COOKIE, ""))
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    body = {"iat": int(time.time()), "state": state, "nonce": nonce,
            "verifier": verifier, "provider": provider, "mode": mode,
            "uid": link_uid, "session_hash": login_bind, "next": _internal_next(next)}
    client_id, _secret, _ = _client(provider)
    params = {"client_id": client_id, "redirect_uri": _redirect_uri(provider),
              "response_type": "code", "state": state, "scope": SCOPES[provider]}
    if provider in ("google", "yahoo", "apple"):
        params["nonce"] = nonce
    if provider == "google":
        params["code_challenge"] = _b64(hashlib.sha256(verifier.encode()).digest())
        params["code_challenge_method"] = "S256"
        params["prompt"] = "select_account"
    # Yahoo otherwise reuses the active browser account, including in custom tabs.
    # This applies to web and mobile, without changing the linked identity rules.
    if provider == "yahoo":
        params["prompt"] = "login"
    if provider == "apple":
        params["response_type"] = "code id_token"
        params["response_mode"] = "form_post"
    if provider == "tiktok":
        params["client_key"] = params.pop("client_id")
    if provider == "instagram":
        params["enable_fb_login"] = "0"
    if mobile_auth_tab and not mobile_direct:raise HTTPException(400,"Invalid mobile sign-in")
    if mobile_direct:
        if mode!="login":raise HTTPException(400,"Invalid mobile sign-in")
        if mobile_auth_tab:body["auth_tab"]=True
        if native_enrollment:
            if not mobile_auth_tab:raise HTTPException(400,"Native authorization required")
            body["native_enrollment"]=True
        from app.react_app.mobile_return import start_direct
        start_direct(db,provider,next,body)
    logger.info("social_oauth_started provider=%s mode=%s", provider, mode)
    response = RedirectResponse(AUTHORIZE[provider] + "?" + urlencode(params),
                                status_code=302)
    # Retain up to four concurrent attempts; evict the oldest signed flows.
    prior=[]
    for name,value in request.cookies.items():
        if name.startswith(FLOW_PREFIX):
            try:
                old=_unseal(value,max_age=FLOW_TTL)
                if _flow_cookie_name(old.get("state")) != name:
                    raise HTTPException(400,"Invalid flow")
                prior.append((old["iat"],name))
            except HTTPException:
                _clear(response,name)
    for _,name in sorted(prior)[:max(0,len(prior)-MAX_FLOW_COOKIES+1)]:
        _clear(response,name)
    _cookie(response,_flow_cookie_name(state),_seal(body),FLOW_TTL,apple_post=(provider=="apple"))
    return response


@router.post("/{provider}/callback")
async def apple_callback(provider: str, request: Request, db=Depends(get_db)):
    if provider != "apple":
        raise HTTPException(405, "Only Apple uses an OAuth form POST callback")
    if int(request.headers.get("content-length") or 0) > 8192:
        raise HTTPException(413, "Apple callback is too large")
    form = await request.form()
    return callback(provider, request, code=str(form.get("code") or ""),
                    state=str(form.get("state") or ""),
                    error=str(form.get("error") or ""), db=db)


@router.get("/apple/finish")
def apple_finish(request: Request, db=Depends(get_db)):
    _ensure_provider("apple")
    _schema_ready(db)
    ticket = _unseal(request.cookies.get(APPLE_BRIDGE_COOKIE, ""), max_age=90)
    if ticket.get("provider") != "apple":
        raise HTTPException(400, "Apple sign-in session invalid")
    response = _finish_verified_identity("apple", ticket["identity"], ticket["flow"], request, db)
    _clear(response, APPLE_BRIDGE_COOKIE)
    return response


def _rejected_google_code_response(provider, request, flow, db):
    """Gracefully handle a repeated one-time Google code without authenticating it.

    Never issue a session from a replay. A previously successful callback may
    already have created a verified session or an HMAC-signed signup ticket.
    Otherwise send the browser back to the sign-in page to restart the flow.
    """
    if flow.get("direct_mobile"):
        from app.react_app.mobile_return import fail_direct
        return fail_direct(db, flow, request)
    destination = "/login?social_error=retry"
    if flow.get("mode") == "login":
        if _has_live_pruvs_session(request, db):
            destination = _internal_next(flow.get("next"))
        else:
            try:
                pending_ticket = _unseal(request.cookies.get(SIGNUP_COOKIE, ""), max_age=900)
                if (pending_ticket.get("provider") == provider and
                        pending_ticket.get("oauth_flow_state") == flow.get("state") and
                        pending_ticket.get("next") == _internal_next(flow.get("next"))):
                    destination = "/register?social=pending&next=" + quote(
                        _internal_next(flow.get("next")), safe="")
            except HTTPException:
                pass
    elif flow.get("mode") == "link":
        destination = "/account?social_error=retry" if _has_live_pruvs_session(request, db) else destination
    response = RedirectResponse(destination, status_code=303, headers={"Cache-Control": "no-store"})
    _clear(response, STATE_COOKIE)
    return response


def _callback_failure(provider, request, flow, db, reason="retry"):
    # Only a verified flow can carry a next URL or select the account page.
    if flow.get("direct_mobile"):
        from app.react_app.mobile_return import fail_direct
        return fail_direct(db, flow, request)
    if flow.get("mode") == "link" and _has_live_pruvs_session(request, db):
        destination = "/account?social_error=" + reason + "#account-social"
    else:
        destination = "/login?social_error=" + reason + "&next=" + quote(
            _internal_next(flow.get("next")), safe="")
    if destination.startswith("/login?"):
        destination += "&provider=" + provider
    response = RedirectResponse(destination, status_code=303,
                                headers={"Cache-Control": "no-store"})
    _clear(response, STATE_COOKIE)
    return response


@router.get("/{provider}/callback")
def callback(provider: str, request: Request, code: str = "", state: str = "",
             error: str = "", db=Depends(get_db)):
    if provider == "apple" and request.method != "POST":
        raise HTTPException(405, "Sign in with Apple requires a POST callback")
    _ensure_provider(provider)
    _schema_ready(db)
    logger.info("social_oauth_callback_received provider=%s", provider)
    from app.react_app import mobile_return as mobile
    try:
        # Only the app-bound, server-side direct flow may survive a lost browser cookie.
        # Ordinary web OAuth still requires its original signed browser cookie.
        flow=mobile.read_direct(db,provider,state) if db is not None else None
        if flow is None:
            flow,cookie=_read_callback_flow(request,provider,state)
            if flow.get("direct_mobile"):raise HTTPException(400,"Mobile flow expired")
        else:cookie=_flow_cookie_name(state)
    except HTTPException:
        return _callback_problem(request,provider)
    if not _claim_callback(db,provider,state):
        if flow.get("direct_mobile"):
            response=mobile.duplicate_direct(db,flow,request)
            _clear(response,cookie)
            return response
        return _callback_problem(request,provider,duplicate=True)
    def finish(response):
        _clear(response,cookie)
        response.headers["Cache-Control"]="no-store"
        response.headers["Referrer-Policy"]="no-referrer"
        return response
    if error or not code or len(code) > 2048:
        # Keep provider details, codes and account identifiers out of logs.
        logger.warning("social_authorization_incomplete provider=%s reason=%s",
                       provider, "denied" if error == "access_denied" else "invalid_response")
        return finish(_callback_failure(provider, request, flow, db, "cancelled"))
    client_id, client_secret, _ = _client(provider)
    try:
        identity = _oauth_identity(provider, code, client_id, client_secret,
                                   _redirect_uri(provider), flow)
    except OAuthCodeRejected:
        return finish(_rejected_google_code_response(provider, request, flow, db))
    except HTTPException as exc:
        if exc.status_code not in (502, 503):
            raise
        logger.warning("social_oauth_callback_failed provider=%s status=%s",
                       provider, exc.status_code)
        return finish(_callback_failure(provider, request, flow, db))
    if not identity["subject"] or len(identity["subject"]) > 255:
        logger.warning("social_oauth_callback_failed provider=%s reason=invalid_subject", provider)
        return finish(_callback_failure(provider, request, flow, db))
    if provider == "apple":
        # Finish from a same-origin GET: the Pruvs session cookie (Lax) isn't
        # sent on Apple's cross-site POST callback.
        response = RedirectResponse("/api/v1/auth/social/apple/finish", status_code=303)
        _cookie(response, APPLE_BRIDGE_COOKIE,
                _seal({"iat":int(time.time()),"provider":"apple",
                       "flow":flow,"identity":identity}),90)
        _clear(response, STATE_COOKIE)
        return finish(response)
    return finish(_finish_verified_identity(provider, identity, flow, request, db))


def _finish_verified_identity(provider, identity, flow, request, db):
    existing = db.query(SocialAccount).filter_by(provider=provider,subject=identity["subject"]).first()
    if flow.get("mode") == "link":
        user, _session = current(request, db)
        if user.id != flow.get("uid") or not secrets.compare_digest(
            digest(request.cookies.get(COOKIE, "")), str(flow.get("session_hash", ""))
        ):
            raise HTTPException(403, "Social account linking session changed")
        if existing and existing.user_id != user.id:
            raise HTTPException(409, "This social identity belongs to another Pruvs account")
        other = db.query(SocialAccount).filter_by(user_id=user.id, provider=provider).first()
        if other and (not existing or other.id != existing.id):
            raise HTTPException(409, "Disconnect the previous identity before linking another")
        if not existing:
            db.add(SocialAccount(user_id=user.id,provider=provider,
                                 subject=identity["subject"],display_name=identity["name"]))
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                raise HTTPException(409, "This provider identity is already linked") from None
        response = RedirectResponse("/account#account-social", status_code=303)
        _clear(response,STATE_COOKIE)
        return response
    if existing:
        user = db.get(User,existing.user_id)
        if not user or user.status != "active":
            raise HTTPException(403, "Account unavailable")
        existing.last_used_at = datetime.utcnow()
        if flow.get("direct_mobile"):
            from app.react_app.mobile_return import finish_direct
            return finish_direct(db,flow,user,request)
        response = RedirectResponse(_internal_next(flow.get("next")),status_code=303)
        issue(db,user,request,response)
        _clear(response,STATE_COOKIE)
        return response
    if flow.get("direct_mobile") and not flow.get("native_enrollment"):
        from app.react_app.mobile_return import enroll_direct
        enroll_direct(db,flow)
    collision = bool(identity.get("verified") and identity.get("email") and
                     db.query(User.id).filter(func.lower(User.email) == identity["email"].strip().lower()).first())
    if collision:
        logger.info("social_signup_collision provider=%s reason=existing_email", provider)
    pending = {"iat":int(time.time()), "provider":provider,
               "link_nonce":secrets.token_urlsafe(32), "existing_only":collision,
               "subject":identity["subject"],"name":identity["name"],
               "email":identity["email"] if identity["verified"] else "",
               "verified":bool(identity["verified"]),"next":_internal_next(flow.get("next")),
               "oauth_flow_state":flow.get("state")}
    if flow.get("direct_mobile") and flow.get("native_enrollment"):
        from app.react_app.mobile_return import finish_direct
        pending["next"] = "/"
        return finish_direct(db,flow,None,request,pending=_seal(pending))
    destination = "/login?social=link&next=" if collision else "/register?social=pending&next="
    response = RedirectResponse(destination + quote(_internal_next(flow.get("next")),safe=""),status_code=303)
    # A verified, previously unlinked provider identity must enter onboarding,
    # even if this authorization browser still has another Pruvs account.
    # This is an explicit login, not mode=link. Revoke only this browser's
    # previous session, exactly as issue() does when switching linked users.
    previous = request.cookies.get(COOKIE,"")
    if previous:
        revoke(db,digest(previous))
        db.commit()
        response.delete_cookie(COOKIE,path="/",secure=secure(),httponly=True,samesite="lax")
        response.delete_cookie(CSRF_COOKIE,path="/",secure=secure(),httponly=False,samesite="lax")
    _cookie(response,SIGNUP_COOKIE,_seal(pending),900)
    _clear(response,STATE_COOKIE)
    return response


@router.get("/pending")
def pending(request: Request, db=Depends(get_db)):
    if not _social_enabled():
        raise HTTPException(503, "Social registration is disabled")
    ticket = _unseal(request.cookies.get(SIGNUP_COOKIE, ""),max_age=900)
    if ticket.get("provider") not in PROVIDERS:
        raise HTTPException(400, "Social registration session invalid")
    _ensure_provider(ticket["provider"])
    verified_email = bool(ticket.get("verified") and ticket.get("email"))
    can_complete = verified_email and not ticket.get("existing_only")
    return {"provider":ticket["provider"],"name":ticket.get("name") or "",
            "email":ticket.get("email") if verified_email else "",
            "can_complete":can_complete,
            "existing_only":bool(ticket.get("existing_only")),
            "requires_email_otp":not verified_email,
            "note": "Verify your email to finish social registration. Existing Pruvs users should sign in and link their provider in Account." if not can_complete else ""}


# Existing-account linking deliberately uses a different OTP purpose from registration,
# login and password reset. A provider's verified email alone is never sufficient.
EXISTING_LINK_PURPOSE = "social_existing_link"


def _existing_ticket(request, db):
    _schema_ready(db)
    if _has_live_pruvs_session(request, db):
        raise HTTPException(409, "Use Account to connect a provider while signed in.")
    ticket = _unseal(request.cookies.get(SIGNUP_COOKIE, ""), max_age=900)
    provider = ticket.get("provider")
    subject = ticket.get("subject")
    if provider not in CONSUMER_PROVIDERS or not isinstance(subject, str) or not subject or len(subject) > 255 or not ticket.get("link_nonce"):
        raise HTTPException(400, "Social sign-in expired. Start again.")
    _ensure_provider(provider)
    if db.query(SocialAccount.id).filter_by(provider=provider, subject=subject).first():
        raise HTTPException(409, "This identity is already linked. Restart sign-in.")
    secret = os.getenv("OTP_SECRET", "").strip()
    if not secret or secret == "dev-secret-change-me":
        raise HTTPException(503, "Email verification is temporarily unavailable.")
    return ticket


def _existing_email(ticket, supplied):
    from app.services.onboarding_otp_service import normalize_email
    if ticket.get("verified") and ticket.get("email"):
        email = normalize_email(ticket["email"])
        if supplied and normalize_email(supplied) != email:
            raise HTTPException(400, "Use the email verified by your sign-in provider.")
        return email
    email = normalize_email(supplied)
    if not email:
        raise HTTPException(422, "Enter your existing Pruvs email address.")
    return email


def _existing_user(db, email, *, lock=False):
    query = db.query(User).filter(func.lower(User.email) == email).order_by(User.id)
    if lock:
        query = query.with_for_update().populate_existing()
    users = query.limit(2).all()
    # Reject legacy duplicate email records, pending registrations and blocked users.
    if len(users) != 1 or users[0].status != "active" or not users[0].is_email_verified:
        return None
    return users[0]


def _existing_context(ticket, user, email):
    # Bind proof to the exact verified provider subject, browser flow, account,
    # current email and password state; never accept an unrelated OTP.
    return hmac.new(_state_secret(), json.dumps([
        "existing-link-v1", ticket["link_nonce"], ticket["provider"], ticket["subject"],
        user.id, email, user.password_hash,
    ], separators=(",", ":")).encode(), hashlib.sha256).hexdigest()


@router.post("/existing/send-code")
def existing_send(data: ExistingLinkStart, request: Request, db=Depends(get_db)):
    from app.services import onboarding_otp_service as otp
    limit(db, request, "social-existing-send", 8)
    ticket = _existing_ticket(request, db)
    email = _existing_email(ticket, data.email)
    user = _existing_user(db, email)
    # Identical response for absent/ambiguous/ineligible accounts, to limit enumeration.
    result = {"challenge_id":secrets.token_urlsafe(32),
              "message":"If an eligible account exists, a verification code has been sent."}
    if not user or db.query(SocialAccount.id).filter_by(user_id=user.id, provider=ticket["provider"]).first():
        return result
    try:
        row, code = otp.create_verification_code(db, user, "email", email, EXISTING_LINK_PURPOSE,
                                                context_value=_existing_context(ticket, user, email))
    except ValueError:
        return result
    delivery = otp._deliver("email", email, code, db=db, row=row)
    if delivery.get("sent") is not True:
        row.status = "failed"
        db.commit()
        return result
    result["challenge_id"] = row.challenge_id
    logger.info("social_existing_link_code_sent provider=%s", ticket["provider"])
    return result


@router.post("/existing/verify-code")
def existing_verify(data: ExistingLinkVerify, request: Request, response: Response, db=Depends(get_db)):
    from app.services import onboarding_otp_service as otp
    from app.services.identity_lock import lock_email
    limit(db, request, "social-existing-verify", 15)
    ticket = _existing_ticket(request, db)
    email = _existing_email(ticket, data.email)
    lock_email(db, email)
    user = _existing_user(db, email, lock=True)
    if not user:
        raise HTTPException(400, "Verification failed. Request a new code or use your existing sign-in method.")
    provider = ticket["provider"]
    if db.query(SocialAccount.id).filter_by(user_id=user.id, provider=provider).first():
        raise HTTPException(409, "This account already has a connected identity for this provider.")
    try:
        verified = otp.verify_code(db, destination_type="email", destination=email, code=data.code,
            purpose=EXISTING_LINK_PURPOSE, challenge_id=data.challenge_id, user_id=user.id,
            context_value=_existing_context(ticket, user, email), commit_success=False)
    except ValueError:
        raise HTTPException(400, "Verification failed. Check the code or request a new one.") from None
    try:
        if verified.id != user.id or verified.status != "active" or not verified.is_email_verified:
            raise HTTPException(409, "Account unavailable.")
        db.add(SocialAccount(user_id=user.id, provider=provider, subject=ticket["subject"],
                             display_name=str(ticket.get("name") or "")[:255],
                             last_used_at=datetime.utcnow()))
        db.flush()
        # issue commits the consumed OTP, link and new session together.
        result = issue(db, user, request, response)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This identity or provider is already connected.") from None
    _clear(response, SIGNUP_COOKIE)
    logger.info("social_existing_link_completed provider=%s", provider)
    return result


@router.post("/complete")
def complete(data: CompleteSignup, request: Request, response: Response,
             db=Depends(get_db)):
    if not _social_enabled():
        raise HTTPException(503, "Social registration is disabled")
    _schema_ready(db)
    limit(db,request,"social-registration",10)
    if _has_live_pruvs_session(request, db):
        raise HTTPException(409, "Sign out first or connect this provider in Account")
    ticket = _unseal(request.cookies.get(SIGNUP_COOKIE, ""),max_age=900)
    if ticket.get("existing_only") or not ticket.get("verified") or not ticket.get("email") or ticket.get("provider") not in ("google","linkedin","yahoo"):
        raise HTTPException(409, "Use verified email registration, then link your social account in Account")
    _ensure_provider(ticket["provider"])
    if not data.accepted_terms or not data.accepted_privacy:
        raise HTTPException(422, "Accept the Terms and Privacy Notice")
    email = str(ticket["email"]).strip().lower()
    from app.beta_enrollment import require_invitation
    require_invitation(email)
    from app.services.identity_lock import lock_email
    lock_email(db, email)
    if db.query(User.id).filter(func.lower(User.email)==email).first():
        logger.info("social_signup_collision provider=%s reason=existing_email", ticket["provider"])
        raise HTTPException(409, "An account already exists. Sign in using your existing method, then connect this provider in Account.")
    if db.query(SocialAccount.id).filter_by(
        provider=ticket["provider"],subject=ticket["subject"]).first():
        raise HTTPException(409, "This provider identity is already connected")
    phone = normalize_signup_phone(data.phone_number,data.phone_country)
    if db.query(User.id).filter_by(phone_number=phone).first():
        logger.info("social_signup_collision provider=%s reason=existing_phone", ticket["provider"])
        raise HTTPException(409, "Phone number already registered. Sign in to your existing Pruvs account.")
    name = " ".join(data.name.split()).strip()
    chosen = (check_username_available(db,data.username) if data.username
              else derive_available_username(db,name))
    now = datetime.utcnow()
    user = User(phone_number=phone,name=name,email=email,status="active",
                username=chosen,username_key=username_key(chosen),
                password_hash=None,is_email_verified=True,is_phone_verified=False,
                accepted_terms=True,accepted_terms_at=now,terms_version=TERMS_VERSION,
                accepted_privacy=True,accepted_privacy_at=now,privacy_version=PRIVACY_VERSION,
                marketing_opt_in=data.marketing_opt_in,
                notifications_opt_in=data.notifications_opt_in, preferred_language=data.preferred_language,
                updated_at=now,last_seen_at=now)
    try:
        db.add(user);db.flush()
        db.add(SocialAccount(user_id=user.id,provider=ticket["provider"],
                             subject=ticket["subject"],display_name=ticket.get("name","")[:255]))
        db.flush()
        result = issue(db,user,request,response)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Another account uses this identity, email or phone number") from None
    _clear(response,SIGNUP_COOKIE)
    return result


@router.post("/complete-email")
def complete_email(data: CompleteEmailSignup, request: Request, response: Response,
                   db=Depends(get_db)):
    """Complete OAuth-assisted signup for a provider lacking verified email.

    The existing Pruvs registration endpoint first collects Terms/Privacy consent,
    a unique email, phone and password and issues an email OTP. Only the Pruvs
    registration OTP (not provider supplied email) can activate the new user.
    """
    if not _social_enabled():
        raise HTTPException(503, "Social registration is disabled")
    _schema_ready(db)
    limit(db, request, "social-registration-otp", 15)
    if _has_live_pruvs_session(request, db):
        raise HTTPException(409, "Sign out before completing social registration")
    ticket = _unseal(request.cookies.get(SIGNUP_COOKIE, ""), max_age=900)
    provider = str(ticket.get("provider") or "")
    if ticket.get("existing_only") or provider not in PROVIDERS or not _configured(provider) or (ticket.get('verified') and ticket.get('email')):
        raise HTTPException(409, "This provider requires a different registration flow")
    subject = str(ticket.get("subject") or "")
    if not subject or len(subject) > 255:
        raise HTTPException(400, "Social provider identity is invalid")
    if db.query(SocialAccount.id).filter_by(provider=provider, subject=subject).first():
        raise HTTPException(409, "This provider identity is already connected")
    # This method only activates a pending registration with a valid OTP
    # matching the email on its Pruvs User record.
    from app.models.verification_code import VerificationCode
    from app.services.onboarding_otp_service import normalize_email, verify_code
    row = db.query(VerificationCode).filter_by(challenge_id=data.challenge_id, purpose="registration", destination=normalize_email(data.email), status="pending").first()
    owner = db.get(User, row.user_id) if row else None
    if not owner or owner.status != "pending_join":
        raise HTTPException(409, "Use your existing sign-in method and connect this provider in Account.")
    if not owner.created_at or (datetime.utcnow() - owner.created_at).total_seconds() > 3600:
        raise HTTPException(409, "Please restart registration or connect the provider after signing in.")
    user = verify_code(db, destination_type="email", destination=data.email, code=data.code,
                       purpose="registration", challenge_id=data.challenge_id, user_id=owner.id, commit_success=False)
    if user.status != "active" or not user.is_email_verified:
        raise HTTPException(403, "Email verification is incomplete")
    # Only a freshly created account may inherit an unlinked external identity.
    # Prevent stale browser tickets being used to link unrelated existing users.
    if not user.created_at or (datetime.utcnow() - user.created_at).total_seconds() > 3600:
        raise HTTPException(409, "Please connect this account in Account after signing in")
    if db.query(SocialAccount.id).filter_by(provider=provider,subject=subject).first():
        raise HTTPException(409, "Social identity has already been linked")
    db.add(SocialAccount(user_id=user.id,provider=provider,
                         subject=subject,display_name=str(ticket.get("name") or "")[:255]))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Social identity is already associated with another account") from None
    result = issue(db,user,request,response)
    _clear(response, SIGNUP_COOKIE)
    return result


@router.get("/accounts")
def accounts(identity=Depends(current),db=Depends(get_db)):
    if not _social_enabled():
        return {"accounts": [], "disabled": True}
    _schema_ready(db)
    rows = db.query(SocialAccount).filter_by(user_id=identity[0].id).order_by(SocialAccount.provider).all()
    return {"accounts": [{"provider":r.provider,"name":r.display_name,
                          "connected_at":r.connected_at.isoformat()} for r in rows]}


@router.delete("/accounts/{provider}")
def unlink(provider: str, identity=Depends(current),db=Depends(get_db)):
    if not _social_enabled():
        raise HTTPException(503, "Social account management is disabled")
    _schema_ready(db)
    if provider not in PROVIDERS:
        raise HTTPException(404, "Provider not supported")
    user = identity[0]
    row = db.query(SocialAccount).filter_by(user_id=user.id,provider=provider).first()
    if not row:
        raise HTTPException(404, "Social identity not connected")
    remaining = db.query(SocialAccount).filter(
        SocialAccount.user_id==user.id, SocialAccount.id!=row.id).count()
    from app.models.passkey_credential import PasskeyCredential
    has_passkey = db.query(PasskeyCredential.id).filter_by(user_id=user.id).first() is not None
    if not user.password_hash and remaining == 0 and not has_passkey:
        raise HTTPException(409, "Set a password or connect another provider before disconnecting your last sign-in method")
    db.delete(row);db.commit()
    return {"ok":True}
