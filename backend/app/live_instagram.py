"""One-time, opt-in Instagram import via a DM to the Pruvs professional inbox."""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, StrictBool

from app.db.database import get_db
from app.react_app.auth import current, limit

links = APIRouter(prefix="/instagram")
hooks = APIRouter(prefix="/hooks/live-instagram")


def setting(k):
    return os.getenv("PRUVS_LIVE_IG_" + k, "").strip()


def configured():
    return all(setting(k) for k in ("USERNAME", "ACCOUNT_ID", "APP_SECRET", "ACCESS_TOKEN", "VERIFY_TOKEN"))


class Consent(BaseModel):
    username: str = Field(pattern=r"^[a-zA-Z0-9._]{1,30}$")
    consent: StrictBool


def digest(code):
    return hashlib.sha256(code.encode()).hexdigest()


def check(f, identity, db, request):
    from app import live
    live.require(configured(), "Instagram import is unavailable.", 503)
    live.require(f.consent, "Consent required.")
    uid = str(identity[0].id)
    limit(db, request, "live-ig-" + uid, 20)
    live.run(db, "DELETE FROM live_actions WHERE kind='ig-link' AND stamp<=:cut", cut=live.now()-600)
    return uid


@links.post("/start")
def start(f: Consent, request: Request, identity=Depends(current), db=Depends(get_db)):
    from app import live
    uid = check(f, identity, db, request)
    code = "PRUVS-" + secrets.token_hex(12)
    live.run(db, """INSERT INTO live_actions(kind,actor,target,note,stamp)
        VALUES('ig-link',:uid,'',:note,:stamp)
        ON CONFLICT(kind,actor,target) DO UPDATE SET note=excluded.note,stamp=excluded.stamp""",
        uid=uid, note=digest(code)+"|"+f.username.lower(), stamp=live.now())
    db.commit()
    return dict(code=code, account=setting("USERNAME"))


@hooks.get("")
def challenge(request: Request):
    from app import live
    q = request.query_params
    live.require(configured() and q.get("hub.mode") == "subscribe" and
                 hmac.compare_digest(q.get("hub.verify_token","").encode(),setting("VERIFY_TOKEN").encode()))
    return Response(q.get("hub.challenge",""), media_type="text/plain")


@hooks.post("")
async def receive(request: Request, db=Depends(get_db)):
    from app import live
    live.require(configured())
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        live.require(len(raw) <= 1048576, "Too large", 413)
    signature = "sha256=" + hmac.new(setting("APP_SECRET").encode(), raw, "sha256").hexdigest()
    live.require(hmac.compare_digest(signature.encode(),request.headers.get("x-hub-signature-256","").encode()))
    payload = json.loads(raw)
    live.require(payload.get("object") == "instagram")
    for entry in payload.get("entry", []):
        if str(entry.get("id")) != setting("ACCOUNT_ID"):
            continue
        for event in entry.get("messaging", []):
            message = event.get("message") or {}
            code = message.get("text","").strip()
            sender = str(event.get("sender",{}).get("id"))
            if (message.get("is_echo") or str(event.get("recipient",{}).get("id")) != setting("ACCOUNT_ID")
                    or not re.fullmatch(r"[0-9]{1,32}",sender) or not re.fullmatch(r"PRUVS-[a-f0-9]{24}",code)):
                continue
            live.run(db, """UPDATE live_actions SET note=note || '|' || :sender WHERE kind='ig-link'
                AND note LIKE :prefix AND stamp>:cut AND note NOT LIKE '%|%|%'""",
                sender=sender, prefix=digest(code)+"|%", cut=live.now()-600)
    db.commit()
    return {"ok": True}


def fetch_photo(sender, username):
    from app import live
    try:
        version = setting("GRAPH_VERSION") or "v24.0"
        response = httpx.get(f"https://graph.instagram.com/{version}/{sender}",
            params={"fields":"username,profile_pic"},
            headers={"Authorization":"Bearer "+setting("ACCESS_TOKEN")},timeout=8)
        response.raise_for_status()
        info = response.json()
        live.require(info.get("username","").lower() == username, "Instagram handle mismatch. Start again.")
        url = info.get("profile_pic") or ""
        parsed = urlsplit(url)
        live.require(parsed.scheme == "https" and parsed.port in (None,443) and not parsed.username
                     and (parsed.hostname or "").endswith((".cdninstagram.com",".fbcdn.net")),
                     "Instagram photo unavailable. Upload a picture instead.",422)
        data = bytearray()
        with httpx.stream("GET",url,follow_redirects=False,timeout=8) as image:
            image.raise_for_status()
            for chunk in image.iter_bytes():
                data.extend(chunk)
                live.require(len(data)<=3000000,"Photo too large.",422)
        return live.clean_image("data:,"+base64.b64encode(data).decode())
    except (httpx.HTTPError,ValueError):
        raise HTTPException(502,"Instagram unavailable. Try again or upload a photo.") from None


@links.post("/preview")
def preview(f: Consent, request: Request, identity=Depends(current), db=Depends(get_db)):
    from app import live
    uid = check(f,identity,db,request)
    result = live.rows(db,"""DELETE FROM live_actions WHERE kind='ig-link' AND actor=:uid
        AND stamp>:cut AND note LIKE '%|%|%' RETURNING note""",uid=uid,cut=live.now()-600)
    db.commit()
    live.require(result,"No message yet. Send your code within ten minutes or start again.",409)
    _, username, sender = result[0]["note"].split("|")
    live.require(f.username.lower()==username,"Handle changed. Start again.")
    return {"photo":fetch_photo(sender,username)}
