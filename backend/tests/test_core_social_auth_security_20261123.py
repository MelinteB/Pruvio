"""Core social authentication security regression tests (no network needed)."""
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import jwt
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import importlib
import pkgutil
import app.models

# Populate SQLAlchemy's complete registry before Base.metadata.create_all.
for _model in pkgutil.iter_modules(app.models.__path__):
    importlib.import_module("app.models." + _model.name)

from app.db.database import Base
from app.models.social_identity import SocialAccount
from app.models.user import User
from app.react_app import social_auth as social


def test_social_disabled_by_default(monkeypatch):
    monkeypatch.delenv("GOOGLE_ENABLED", raising=False)
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-secret")
    assert not social._configured("google")


def test_google_needs_only_short_environment_names(monkeypatch):
    for old in ("PRUVS_SOCIAL_GOOGLE_CLIENT_ID", "PRUVS_SOCIAL_GOOGLE_CLIENT_SECRET",
                "PRUVS_SOCIAL_GOOGLE_ENABLED", "PRUVS_SOCIAL_LOGIN_ENABLED",
                "PRUVS_SOCIAL_AUTH_STATE_SECRET"):
        monkeypatch.delenv(old, raising=False)
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "unit-test-google-secret")
    monkeypatch.setenv("GOOGLE_ENABLED", "true")
    assert social._configured("google")
    assert social._client("google") == ("test-client", "unit-test-google-secret", True)
    assert not social._configured("yahoo")
    ticket = social._seal({"iat":int(time.time()), "provider":"google"})
    assert social._unseal(ticket, max_age=600)["provider"] == "google"
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "rotated-google-secret")
    with pytest.raises(HTTPException):
        social._unseal(ticket, max_age=600)


def test_signed_state_rejects_tamper_and_expiry(monkeypatch):
    monkeypatch.setenv("PRUVS_SOCIAL_AUTH_STATE_SECRET","x"*40)
    body={"iat":int(time.time()),"state":"abc","provider":"google"}
    ticket=social._seal(body)
    assert social._unseal(ticket,max_age=600)==body
    with pytest.raises(HTTPException):
        social._unseal(ticket[:-2]+"zz",max_age=600)
    old=social._seal({"iat":int(time.time())-901,"state":"old"})
    with pytest.raises(HTTPException):
        social._unseal(old,max_age=600)


def test_never_redirect_externally():
    assert social._internal_next("https://evil.test") == "/"
    assert social._internal_next("//evil.test") == "/"
    assert social._internal_next("/\\evil.test") == "/"
    assert social._internal_next("/bills") == "/bills"


def test_oidc_requires_signed_token_verified_email_and_matching_nonce(monkeypatch):
    from cryptography.hazmat.primitives.asymmetric import rsa
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    now=datetime.now(timezone.utc)
    claims={"iss":"https://accounts.google.com","aud":"client-123",
            "sub":"opaque-user-sub","email":"reader@example.test",
            "email_verified":True,"name":"Reader",
            "nonce":"unique-state","iat":now,"exp":now+timedelta(minutes=10)}
    raw=jwt.encode(claims,key,algorithm="RS256")
    monkeypatch.setattr(social.jwt,"PyJWKClient",
        lambda uri: SimpleNamespace(get_signing_key_from_jwt=lambda token:SimpleNamespace(key=key.public_key())))
    result=social._oidc_identity("google",{"id_token":raw},"client-123","unique-state")
    assert result["subject"]=="opaque-user-sub"
    assert result["verified"] is True
    with pytest.raises(HTTPException):
        social._oidc_identity("google",{"id_token":raw},"client-123","wrong-nonce")
    with pytest.raises(HTTPException):
        social._oidc_identity("google",{"id_token":raw},"other-app","unique-state")


def test_provider_subject_unique_and_not_email_derived():
    import app.models
    engine=create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user=User(id=1,phone_number="+40000000000",username="reader",
                  username_key="reader",name="Reader",email="reader@example.test",
                  status="active",is_email_verified=True)
        db.add(user);db.flush()
        db.add(SocialAccount(user_id=user.id,provider="google",
                             subject="provider-only-sub",display_name="Reader"))
        db.commit()
        row=db.query(SocialAccount).first()
        assert row.subject=="provider-only-sub"
        assert row.subject!=user.email


def test_apple_requires_full_staging_configuration(monkeypatch):
    monkeypatch.setenv("PRUVS_SOCIAL_LOGIN_ENABLED", "true")
    monkeypatch.setenv("PRUVS_SOCIAL_APPLE_ENABLED", "true")
    monkeypatch.setenv("PRUVS_SOCIAL_APPLE_CLIENT_ID", "io.pruvs.staging")
    monkeypatch.setenv("PRUVS_SOCIAL_AUTH_STATE_SECRET", "k"*40)
    for key in ("PRUVS_SOCIAL_APPLE_TEAM_ID", "PRUVS_SOCIAL_APPLE_KEY_ID",
                "PRUVS_SOCIAL_APPLE_PRIVATE_KEY_BASE64"):
        monkeypatch.delenv(key, raising=False)
    assert not social._configured("apple")


def test_apple_web_client_secret_is_es256_signed(monkeypatch):
    import base64
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives import serialization
    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(serialization.Encoding.PEM,
                            serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption())
    monkeypatch.setenv("PRUVS_SOCIAL_APPLE_PRIVATE_KEY_BASE64",
                       base64.b64encode(pem).decode())
    monkeypatch.setenv("PRUVS_SOCIAL_APPLE_TEAM_ID", "MYTEAMID09")
    monkeypatch.setenv("PRUVS_SOCIAL_APPLE_KEY_ID", "MYKEYID123")
    token = social._apple_client_secret("io.pruvs.staging")
    claims = jwt.decode(token, key.public_key(), algorithms=["ES256"],
                        audience="https://appleid.apple.com",
                        options={"require":["iss", "aud", "sub", "iat", "exp"]})
    assert claims["iss"] == "MYTEAMID09"
    assert claims["sub"] == "io.pruvs.staging"
    assert jwt.get_unverified_header(token)["kid"] == "MYKEYID123"
    assert 0 < claims["exp"] - claims["iat"] <= 86400*7


def test_apple_oidc_checks_issuer_audience_nonce_and_email_verification(monkeypatch):
    from cryptography.hazmat.primitives.asymmetric import rsa
    key = rsa.generate_private_key(public_exponent=65537,key_size=2048)
    now = datetime.now(timezone.utc)
    claims = {"iss":"https://appleid.apple.com", "aud":"io.pruvs.staging",
              "sub":"apple-subject-opaque", "email":"relay@privaterelay.appleid.com",
              "email_verified":"true", "nonce":"apple-test-nonce",
              "iat":now, "exp":now+timedelta(minutes=3)}
    raw = jwt.encode(claims,key,algorithm="RS256")
    monkeypatch.setattr(social.jwt,"PyJWKClient",
        lambda uri: SimpleNamespace(get_signing_key_from_jwt=
            lambda token:SimpleNamespace(key=key.public_key())))
    result = social._oidc_identity("apple",{"id_token":raw},
                                   "io.pruvs.staging","apple-test-nonce")
    assert result["subject"] == "apple-subject-opaque"
    assert result["verified"] is True
    with pytest.raises(HTTPException):
        social._oidc_identity("apple", {"id_token":raw},
                              "io.pruvs.staging", "wrong-nonce")
    with pytest.raises(HTTPException):
        social._oidc_identity("apple", {"id_token":raw},
                              "io.other.client", "apple-test-nonce")


def test_apple_formpost_cookie_is_separate_from_session(monkeypatch):
    from fastapi.responses import RedirectResponse
    monkeypatch.setenv("PUBLIC_BASE_URL","https://pruvs-core-staging.onrender.com")
    response = RedirectResponse("/api/v1/auth/social/apple/callback")
    social._cookie(response, social.STATE_COOKIE, "test-token", 600, apple_post=True)
    cookie = response.headers["set-cookie"].lower()
    assert "samesite=none" in cookie
    assert "secure" in cookie
    assert "httponly" in cookie
    assert social.STATE_COOKIE in cookie
    assert social.COOKIE not in cookie


def test_apple_callback_routes_registered():
    paths = {(route.path, tuple(sorted(route.methods or ()))) for route in social.router.routes}
    assert ("/api/v1/auth/social/{provider}/callback", ("POST",)) in paths
    assert ("/api/v1/auth/social/apple/finish", ("GET",)) in paths

def test_all_provider_start_urls_preserve_mobile_and_web_destination(monkeypatch):
    from urllib.parse import urlparse, parse_qs
    from starlette.requests import Request
    from app.react_app import social_auth as social
    monkeypatch.setattr(social,'_ensure_provider',lambda p:None)
    monkeypatch.setattr(social,'_schema_ready',lambda db:None)
    monkeypatch.setattr(social,'limit',lambda *args:None)
    monkeypatch.setattr(social,'_client',lambda p:('fixture-client','fixture-secret',True))
    monkeypatch.setattr(social,'_redirect_uri',lambda p:'https://pruvs.io/api/v1/auth/social/'+p+'/callback')
    monkeypatch.setenv('PRUVS_SOCIAL_AUTH_STATE_SECRET','k'*40)
    monkeypatch.setenv('PUBLIC_BASE_URL','https://pruvs.io')
    req=Request({'type':'http','method':'GET','scheme':'https','path':'/','headers':[(b'host',b'pruvs.io')],'query_string':b''})
    for provider in social.CONSUMER_PROVIDERS:
        for destination in ('/history','/mobile-return?state='+'a'*64+'&app=io.pruvs.core.qa'):
            response=social.start(provider,req,mode='login',next=destination,db=None)
            target=urlparse(response.headers['location'])
            assert target.netloc==urlparse(social.AUTHORIZE[provider]).netloc
            params=parse_qs(target.query)
            assert params['state'] and params['redirect_uri'][0].endswith('/'+provider+'/callback')
            if provider=='google':assert params['prompt']==['select_account']
            if provider=='yahoo':assert params['prompt']==['login']
            from http.cookies import SimpleCookie
            cookies=SimpleCookie()
            cookies.load(response.headers['set-cookie'])
            flow=social._unseal(cookies[social._flow_cookie_name(params['state'][0])].value,max_age=600)
            assert flow['next']==destination
            assert flow['provider']==provider

def test_separate_browser_flows_never_overwrite_each_other(monkeypatch):
    from starlette.requests import Request
    from http.cookies import SimpleCookie
    from urllib.parse import urlparse,parse_qs
    monkeypatch.setenv("PRUVS_SOCIAL_AUTH_STATE_SECRET","x"*40)
    monkeypatch.setattr(social,"_ensure_provider",lambda p:None)
    monkeypatch.setattr(social,"_schema_ready",lambda db:None)
    monkeypatch.setattr(social,"limit",lambda *a:None)
    monkeypatch.setattr(social,"_client",lambda p:("fixture","secret",True))
    def req(cookie=""):
        return Request({"type":"http","method":"GET","path":"/","headers":[(b"cookie",cookie.encode())],"query_string":b"","scheme":"https"})
    cookies={}
    states=[]
    for provider in ("google","yahoo","google"):
        response=social.start(provider,req("; ".join(k+"="+v for k,v in cookies.items())),mode="login",next="/history",db=None)
        state=parse_qs(urlparse(response.headers["location"]).query)["state"][0]
        jar=SimpleCookie();jar.load(response.headers["set-cookie"])
        name=social._flow_cookie_name(state)
        cookies[name]=jar[name].value
        states.append((provider,state))
    request=req("; ".join(k+"="+v for k,v in cookies.items()))
    for provider,state in states:
        flow,name=social._read_callback_flow(request,provider,state)
        assert flow["provider"]==provider and flow["next"]=="/history"
        assert name==social._flow_cookie_name(state)
    with pytest.raises(HTTPException):social._read_callback_flow(request,"facebook",states[0][1])
    with pytest.raises(HTTPException):social._read_callback_flow(req(),"google",states[0][1])
    with pytest.raises(HTTPException):social._read_callback_flow(request,"google","z"*43)


def test_duplicate_callback_claim_is_atomic(tmp_path):
    engine=create_engine("sqlite:///"+str(tmp_path/"social-claim.sqlite"))
    from app.models.react_session import ReactChallenge
    ReactChallenge.__table__.create(engine)
    with Session(engine) as first,Session(engine) as second:
        assert social._claim_callback(first,"google","a"*43)
        assert not social._claim_callback(second,"google","a"*43)
        assert social._claim_callback(second,"yahoo","b"*43)


def test_invalid_callback_displays_safe_recovery_not_json(monkeypatch):
    from starlette.requests import Request
    monkeypatch.setattr(social,"_ensure_provider",lambda p:None)
    monkeypatch.setattr(social,"_schema_ready",lambda db:None)
    monkeypatch.setenv("PRUVS_SOCIAL_AUTH_STATE_SECRET","x"*40)
    req=Request({"type":"http","method":"GET","path":"/","headers":[],"query_string":b""})
    response=social.callback("google",req,code="private-code",state="a"*43,db=None)
    assert response.status_code==400
    assert response.headers["content-type"].startswith("text/html")
    assert b"private-code" not in response.body
    assert b"Return to the Pruvs app" in response.body
    assert response.headers["cache-control"]=="no-store"

def test_new_provider_account_switches_browser_to_registration(tmp_path,monkeypatch):
    from app.models.react_session import ReactSession
    from starlette.requests import Request
    from http.cookies import SimpleCookie
    from urllib.parse import parse_qs,urlparse
    monkeypatch.setenv("PRUVS_SOCIAL_AUTH_STATE_SECRET","k"*40)
    monkeypatch.setenv("GOOGLE_ENABLED","true")
    monkeypatch.setenv("GOOGLE_CLIENT_ID","fixture-client")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET","fixture-secret")
    monkeypatch.setenv("PUBLIC_BASE_URL","https://pruvs.io")
    engine=create_engine("sqlite:///"+str(tmp_path/"social-new-account.sqlite"))
    Base.metadata.create_all(engine)
    def req(cookie=""):
        return Request({"type":"http","method":"GET","path":"/","headers":[(b"cookie",cookie.encode())],"query_string":b"","scheme":"https","client":("127.0.0.1",1234)})
    destination="/mobile-return?state="+"a"*64+"&app=io.pruvs.core.qa"
    with Session(engine) as db:
        old=User(name="Existing",email="existing@example.test",phone_number="+40721111111",username="existing",username_key="existing",status="active",is_email_verified=True)
        db.add(old);db.flush()
        old_id=old.id
        db.add(ReactSession(token_hash=social.digest("old-browser"),user_id=old_id,csrf_hash="fixture",expires_at=datetime.utcnow()+timedelta(days=1)))
        db.add(ReactSession(token_hash=social.digest("other-device"),user_id=old_id,csrf_hash="fixture",expires_at=datetime.utcnow()+timedelta(days=1)))
        db.commit()
        identity={"subject":"new-google-subject","name":"New User","email":"new@example.test","verified":True}
        flow={"mode":"login","next":destination,"state":"b"*43}
        response=social._finish_verified_identity("google",identity,flow,req(social.COOKIE+"=old-browser"),db)
        assert response.status_code==303
        assert urlparse(response.headers["location"]).path=="/register"
        assert parse_qs(urlparse(response.headers["location"]).query)=={"social":["pending"],"next":[destination]}
        assert db.get(ReactSession,social.digest("old-browser")) is None
        assert db.get(ReactSession,social.digest("other-device")) is not None
        assert db.query(User).count()==1
        jar=SimpleCookie()
        for value in response.headers.getlist("set-cookie"):jar.load(value)
        assert jar[social.COOKIE]["max-age"]=="0"
        ticket=jar[social.SIGNUP_COOKIE].value
        pending=social.pending(req(social.SIGNUP_COOKIE+"="+ticket),db=db)
        assert pending["can_complete"] is True
        assert pending["email"]=="new@example.test"
        form=social.CompleteSignup(name="New User",username="new.user",phone_number="0722222222",phone_country="RO",accepted_terms=True,accepted_privacy=True)
        from fastapi import Response
        result=social.complete(form,req(social.SIGNUP_COOKIE+"="+ticket),Response(),db=db)
        assert result["user"]["email"]=="new@example.test"
        assert result["user"]["id"]!=old_id
        assert db.query(User).count()==2
        assert db.query(SocialAccount).filter_by(provider="google",subject=identity["subject"]).one().user_id==result["user"]["id"]
        assert db.get(ReactSession,social.digest("other-device")) is not None


def test_new_social_identity_with_existing_email_requires_link_verification(tmp_path,monkeypatch):
    from starlette.requests import Request
    from urllib.parse import urlparse
    monkeypatch.setenv("PRUVS_SOCIAL_AUTH_STATE_SECRET","k"*40)
    engine=create_engine("sqlite:///"+str(tmp_path/"social-collision.sqlite"))
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(User(name="Existing",email="same@example.test",phone_number="+40721111111",username="same",username_key="same",status="active",is_email_verified=True))
        db.commit()
        req=Request({"type":"http","method":"GET","path":"/","headers":[],"query_string":b""})
        response=social._finish_verified_identity("google",{"subject":"unlinked","name":"Same","email":"same@example.test","verified":True},{"mode":"login","next":"/","state":"c"*43},req,db)
        assert urlparse(response.headers["location"]).path=="/login"
        assert "social=link" in response.headers["location"]
        assert db.query(User).count()==1
        assert db.query(SocialAccount).count()==0

@pytest.mark.parametrize("provider",["google","yahoo","facebook","tiktok","linkedin"])
@pytest.mark.parametrize("auth_tab",[False,True])
def test_direct_mobile_provider_matches_web_and_returns_to_original_device(tmp_path,monkeypatch,provider,auth_tab):
    from app.react_app import mobile_return as mobile
    from app.models.react_session import ReactChallenge
    from starlette.requests import Request
    from fastapi import Response
    from urllib.parse import urlparse,parse_qs
    from http.cookies import SimpleCookie
    from unittest.mock import Mock
    import re
    monkeypatch.setenv("PRUVS_SOCIAL_AUTH_STATE_SECRET","test-key-"*5)
    monkeypatch.setenv("PUBLIC_BASE_URL","https://pruvs.io")
    monkeypatch.setattr(social,"_ensure_provider",lambda p:None)
    monkeypatch.setattr(social,"_client",lambda p:("fixture-client","fixture-secret",True))
    monkeypatch.setattr(social,"limit",lambda *a:None)
    monkeypatch.setattr(mobile,"limit",lambda *a:None)
    engine=create_engine("sqlite:///"+str(tmp_path/"direct-provider.sqlite"))
    Base.metadata.create_all(engine)
    req=Request({"type":"http","method":"GET","path":"/","headers":[(b"user-agent",b"Android")],"query_string":b"","scheme":"https"})
    with Session(engine) as db:
        user=User(name="Linked",email="linked@example.test",phone_number="+40721123456",username="linked",username_key="linked",status="active",is_email_verified=True)
        db.add(user);db.flush()
        db.add(SocialAccount(user_id=user.id,provider=provider,subject="fixture-subject"))
        db.commit()
        uid=user.id
        # Both Web and mobile use the same provider client, scope and callback.
        web=social.start(provider,req,mode="login",next="/history",db=db)
        app_response=Response()
        params=mobile.begin_direct(mobile.DirectBegin(provider=provider,app="io.pruvs.core.qa"),req,app_response,db)
        next_url="/mobile-return?state="+params["state"]+"&app=io.pruvs.core.qa"
        start=social.start(provider,req,mode="login",next=next_url,db=db,mobile_direct=True,mobile_auth_tab=auth_tab)
        w=urlparse(web.headers["location"]);a=urlparse(start.headers["location"])
        assert (w.scheme,w.netloc,w.path)==(a.scheme,a.netloc,a.path)
        wq=parse_qs(w.query);aq=parse_qs(a.query)
        for key in ("client_id","client_key","redirect_uri","response_type","scope","prompt","code_challenge_method"):
            assert wq.get(key)==aq.get(key)
        assert wq["state"]!=aq["state"]
        assert "client_secret" not in aq
        if provider=="tiktok":assert aq["client_key"]==["fixture-client"] and "client_id" not in aq
        identity={"subject":"fixture-subject","name":"Linked","email":"linked@example.test","verified":True}
        exchange=Mock(return_value=identity)
        monkeypatch.setattr(social,"_oauth_identity",exchange)
        # Simulate the provider returning in a different browser cookie context.
        # The direct callback must not create a web session or issue a code twice.
        page=social.callback(provider,req,code="fixture-code",state=aq["state"][0],db=db)
        if auth_tab:
            assert page.status_code==303
            destination=urlparse(page.headers["location"])
            assert (destination.scheme,destination.netloc,destination.path)==("io.pruvs.core.qa","auth","/complete")
            fields=parse_qs(destination.fragment)
            assert fields["state"]==[params["state"]]
            assert set(fields)=={"state","code"}
            code=fields["code"][0]
            assert page.headers["cache-control"]=="no-store"
        else:
            assert page.status_code==200
            code=re.search(r"code=([A-Za-z0-9_-]{43})",page.body.decode()).group(1)
            assert "package=io.pruvs.core.qa" in page.body.decode()
        assert all(not header.startswith(social.COOKIE+"=") for header in page.headers.getlist("set-cookie"))
        duplicate=social.callback(provider,req,code="fixture-code",state=aq["state"][0],db=db)
        assert duplicate.status_code==page.status_code
        if auth_tab:
            assert duplicate.headers["location"]==page.headers["location"]
        else:
            assert re.search(r"code=([A-Za-z0-9_-]{43})",duplicate.body.decode()).group(1)==code
        exchange.assert_called_once()
        # A normal web callback without its cookie must remain rejected.
        assert social.callback(provider,req,code="fixture-code",state=wq["state"][0],db=db).status_code==400
        jar=SimpleCookie();jar.load(app_response.headers["set-cookie"])
        bound=Request({"type":"http","method":"POST","path":"/","headers":[(b"cookie",(mobile.BINDING+"="+jar[mobile.BINDING].value).encode())],"query_string":b""})
        body=mobile.Exchange(**params,code=code)
        with pytest.raises(HTTPException):mobile.exchange_direct(body,req,Response(),db)
        assert mobile.exchange_direct(body,bound,Response(),db)["user"]["id"]==uid
        again=social.callback(provider,req,code="fixture-code",state=aq["state"][0],db=db)
        assert exchange.call_count==1
        if auth_tab:
            assert parse_qs(urlparse(again.headers["location"]).fragment)=={"state":[params["state"]],"done":["1"]}
        else:
            assert "done=1" in again.body.decode() and code not in again.body.decode()
        with pytest.raises(HTTPException):mobile.exchange_direct(body,bound,Response(),db)
def test_cancel_only_original_unverified_registration(tmp_path):
    from fastapi import Response
    from starlette.requests import Request
    from app.react_app import registration_draft as draft
    from app.models.verification_code import VerificationCode
    from http.cookies import SimpleCookie
    engine=create_engine("sqlite:///"+str(tmp_path/"draft.sqlite"))
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        u=User(name='Draft',email='draft@example.test',phone_number='+40721111111',username='draft',username_key='draft',status='pending_join',is_email_verified=False,is_phone_verified=False)
        db.add(u);db.commit();uid=u.id
        res=Response();draft.bind(db,u,res)
        jar=SimpleCookie();jar.load(res.headers['set-cookie'])
        def req(value):
            return Request({'type':'http','method':'POST','path':'/','headers':[(b'cookie',value.encode())],'query_string':b''})
        assert draft.cancel(db,req(''),Response())['released'] is False
        assert db.get(User,uid).email=='draft@example.test'
        assert draft.cancel(db,req(draft.COOKIE+'='+jar[draft.COOKIE].value),Response())['released'] is True
        assert db.get(User,uid).status=='cancelled_registration'
        assert db.get(User,uid).email is None
        assert db.get(User,uid).phone_number!='+40721111111'
        assert draft.cancel(db,req(draft.COOKIE+'='+jar[draft.COOKIE].value),Response())['released'] is False

def test_cancel_never_releases_activated_account(tmp_path):
    from fastapi import Response
    from starlette.requests import Request
    from app.react_app import registration_draft as draft
    from http.cookies import SimpleCookie
    engine=create_engine("sqlite:///"+str(tmp_path/"active-draft.sqlite"))
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        u=User(name='Active',email='active@example.test',phone_number='+40721111112',username='active',username_key='active',status='pending_join')
        db.add(u);db.commit();res=Response();draft.bind(db,u,res)
        jar=SimpleCookie();jar.load(res.headers['set-cookie'])
        u.status='active';u.is_email_verified=True;db.commit()
        req=Request({'type':'http','method':'POST','path':'/','headers':[(b'cookie',(draft.COOKIE+'='+jar[draft.COOKIE].value).encode())],'query_string':b''})
        assert draft.cancel(db,req,Response())['released'] is False
        assert u.status=='active' and u.email=='active@example.test'
