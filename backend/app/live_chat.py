"""Private Live conversations. WebSockets only signal changes; all data is reauthorized over HTTPS."""

import asyncio, base64, json, wave
from datetime import datetime
from io import BytesIO
from typing import Literal
from threading import Lock
from fastapi import APIRouter, Depends, Request, WebSocket, WebSocketDisconnect
from PIL import Image, ImageOps
from pydantic import Field
from app.db.database import get_db, SessionLocal
from app.models.react_session import ReactSession
from app.react_app.auth import current, limit, origin_allowed, COOKIE, digest
from app.services.push_service import enqueue
from app.live import (
    Clean,
    rows,
    run,
    now,
    key,
    enrolled,
    private,
    mine,
    visible_peers,
    active,
    require,
    clean_image,
)

router = APIRouter(
    prefix="/api/v1/live/chat", dependencies=[Depends(private), Depends(enrolled)]
)
sockets = APIRouter()
clients = {}
mutex = Lock()
DAY = 86400
MATCH = {
    "Meet": {"Meet", "Social"},
    "Social": {"Social", "Meet", "Groups", "Invitations"},
    "Flirt": {"Flirt"},
    "Groups": {"Groups", "Social"},
    "Invitations": {"Social", "Invitations"},
    "Networking": {"Networking"},
}


def matches(a, b):
    return any(MATCH.get(x, set()).intersection(b.split(",")) for x in a.split(","))


def signal(ids):
    with mutex:
        for uid in set(ids):
            for loop, event in clients.get(uid, set()):
                if not loop.is_closed():
                    loop.call_soon_threadsafe(event.set)


def session_uid(token):
    with SessionLocal() as db:
        s = db.get(ReactSession, token)
        if s and s.expires_at > datetime.utcnow():
            return s.user_id


@sockets.websocket("/api/v1/live/chat/events")
async def watch(ws: WebSocket):
    if not origin_allowed(ws.headers.get("origin")) or not ws.cookies.get(COOKIE):
        return await ws.close(code=1008)
    token = digest(ws.cookies[COOKIE])
    uid = await asyncio.to_thread(session_uid, token)
    if not uid:
        return await ws.close(code=1008)
    await ws.accept()
    event = asyncio.Event()
    item = (asyncio.get_running_loop(), event)
    with mutex:
        clients.setdefault(uid, set()).add(item)
    try:
        while True:
            try:
                await asyncio.wait_for(event.wait(), 20)
            except asyncio.TimeoutError:
                if await asyncio.to_thread(session_uid, token) != uid:
                    return await ws.close(code=1008)
            await ws.send_text("refresh" if event.is_set() else "ping")
            event.clear()
    except (WebSocketDisconnect, RuntimeError, OSError):
        pass
    finally:
        with mutex:
            clients[uid].discard(item)
            if not clients[uid]:
                clients.pop(uid)


def lock(db):
    return " FOR UPDATE" if db.get_bind().dialect.name == "postgresql" else ""


def notice(db, ids):
    for uid in set(ids):
        enqueue(
            db,
            uid,
            "live_chat",
            "Pruvs Live",
            "New chat activity · Open Live to view.",
            "/live?tab=chats",
        )


def done(db, ids, **result):
    db.commit()
    signal(ids)
    return result


def upload(value, kind):
    try:
        raw = base64.b64decode(value.split(",", 1)[1], validate=True)
        out = BytesIO()
        if kind == "voice":
            with wave.open(BytesIO(raw), "rb") as audio:
                assert_audio = (
                    audio.getnchannels() == 1
                    and audio.getframerate() == 16000
                    and audio.getsampwidth() == 2
                    and 0 < audio.getnframes() <= 720000
                )
                if not assert_audio:
                    raise ValueError
                with wave.open(out, "wb") as dest:
                    dest.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                    dest.writeframes(audio.readframes(audio.getnframes()))
            mime = "audio/wav"
        else:
            with Image.open(
                BytesIO(raw),
                formats=["GIF"] if kind == "gif" else ["PNG", "JPEG", "WEBP"],
            ) as img:
                if max(img.size) > 2048:
                    raise ValueError
                if kind == "gif":
                    if max(img.size) > 320:
                        raise ValueError
                    frames = []
                    for i in range(41):
                        try:
                            img.seek(i)
                        except EOFError:
                            break
                        if i >= 40:
                            raise ValueError
                        frame = img.convert("RGB")
                        frame.info.clear()
                        frames.append(frame)
                    frames[0].save(
                        out,
                        "GIF",
                        save_all=True,
                        append_images=frames[1:],
                        duration=100,
                        loop=0,
                    )
                    mime = "image/gif"
                else:
                    photo = ImageOps.exif_transpose(img).convert("RGB")
                    photo.thumbnail((1280, 1280))
                    photo.info.clear()
                    photo.save(out, "JPEG", quality=84)
                    mime = "image/jpeg"
        if not 0 < out.tell() <= 1500000:
            raise ValueError
        return "data:" + mime + ";base64," + base64.b64encode(out.getvalue()).decode()
    except Exception:
        require(
            False,
            "Invalid or oversized attachment. Choose a smaller image or record up to 45 seconds.",
            422,
        )


def context(db, identity):
    p = mine(db, identity)
    p = p[0] if p and not p[0]["away"] else None
    return p, {r["token"]: r for r in visible_peers(db, p, photos=False)} if p else {}


def participants(db, c):
    return {
        r["uid"]: r
        for r in rows(db, "SELECT * FROM live_members WHERE chat=:id", id=c["id"])
    }


def allowed(db, c, members, uid, p, peers):
    """Return open, paused, invite, waiting, discover or None. Never disclose a guest list to applicants."""
    me = members.get(uid)
    if me and me["state"] == "removed":
        return None
    if c["pair_key"]:
        if not me or len(members) != 2:
            return None
        other = next(i for i in members if i != uid)
        if not rows(
            db,
            """SELECT 1 FROM users u JOIN live_profiles lp ON lp.uid=u.id AND lp.phone=u.phone_number
    WHERE u.id=:other AND u.status='active' AND lp.status='active' AND u.is_email_verified
    AND NOT EXISTS (SELECT 1 FROM live_actions WHERE (kind='suspend' AND actor=:b)
    OR (kind='block' AND ((actor=:a AND target=:b) OR (actor=:b AND target=:a))))""",
            other=other,
            a=str(uid),
            b=str(other),
        ):
            return None
        if c["until_at"] is None:
            return "open"
        return (
            "open"
            if p
            and me["presence"] == p["token"]
            and members[other]["presence"] in peers
            else "paused"
        )
    if (
        not p
        or c["venue"] != p["venue"]
        or c["sandbox"] != int(p["token"].startswith("test:"))
        or not matches(p["modes"], c["audience"])
    ):
        return None
    if (
        not me
        and c["policy"] == "approval"
        and c["owner_id"] not in [r["uid"] for r in peers.values()]
    ):
        return None
    if me and me["presence"] != p["token"]:
        return None
    if not me and c["policy"] == "private":
        return None
    if not me or me["state"] != "joined":
        if rows(
            db,
            """SELECT 1 FROM live_actions WHERE kind='block' AND
         ((actor=:u AND target=:o) OR (actor=:o AND target=:u))""",
            u=str(uid),
            o=str(c["owner_id"]),
        ):
            return None
    # Active participants must remain visible to one another. A checked-out member cannot read the group.
    live_tokens = {
        r["token"]
        for r in active(
            db, "p.token", " AND p.venue=:venue AND p.away IS NULL", venue=c["venue"]
        )
    }
    if any(
        i != uid
        and m["state"] == "joined"
        and m["presence"] in live_tokens
        and m["presence"] not in peers
        for i, m in members.items()
    ):
        return None
    if not me:
        return "discover"
    return {"joined": "open", "invited": "invite", "requested": "waiting"}.get(
        me["state"]
    )


def get_chat(db, identity, cid, write=False):
    uid = identity[0].id
    found = rows(
        db,
        "SELECT * FROM live_chats WHERE id=:id AND (until_at IS NULL OR until_at>:t)"
        + (lock(db) if write else ""),
        id=cid,
        t=now(),
    )
    require(found, "Conversation ended or unavailable.", 404)
    c = found[0]
    members = participants(db, c)
    p, peers = context(db, identity)
    status = allowed(db, c, members, uid, p, peers)
    require(status, "You no longer have access to this chat.")
    return c, members, status, p, peers


def add(db, c, person, state):
    run(
        db,
        """INSERT INTO live_members(chat,uid,handle,presence,nickname,state,first_no,seen,delivered)
 VALUES(:c,:u,:h,:p,:n,:s,:f,:last,:last)""",
        c=c["id"],
        u=person["uid"],
        h=key(),
        p=person["token"],
        n=person["alias"],
        s=state,
        f=c["serial_no"] + 1,
        last=c["serial_no"],
    )


def joined(members, uid, peers, direct):
    return [
        i
        for i, m in members.items()
        if m["state"] == "joined" and (direct or i == uid or m["presence"] in peers)
    ]


class Create(Clean):
    target: str = Field("", max_length=40)
    intro: str = Field("", max_length=240)
    title: str = Field("", max_length=48)
    about: str = Field("", max_length=180)
    avatar: str = Field("", max_length=600000)
    audience: str = Field("Groups", max_length=24)
    policy: Literal["public", "approval", "private"] = "public"
    capacity: int = Field(8, ge=2, le=30)
    hours: int = Field(3, ge=1, le=24)
    invites: list[str] = Field(default_factory=list, max_length=29)


@router.post("/create")
def create(f: Create, request: Request, identity=Depends(current), db=Depends(get_db)):
    uid = identity[0].id
    limit(db, request, "live-create-" + str(uid), 25)
    p, peers = context(db, identity)
    require(p, "Check in at a venue first.")
    cid = key()
    pair = None
    deadline = now() + f.hours * 3600
    recipients = []
    if f.target:
        other = peers.get(f.target)
        require(
            other and matches(p["modes"], other["modes"]),
            "Choose someone with a shared availability.",
        )
        a, b = p["token"], f.target
        waves = rows(
            db,
            "SELECT kind,actor FROM live_actions WHERE kind IN ('wave','decline') AND ((actor=:a AND target=:b) OR (actor=:b AND target=:a))",
            a=a,
            b=b,
        )
        require(not any(r["kind"] == "decline" for r in waves), "Request closed.")
        if len(waves) < 2:
            require(
                not any(r["actor"] == a for r in waves),
                "Your wave has already been sent.",
                409,
            )
            run(
                db,
                "INSERT INTO live_actions VALUES('wave',:a,:b,:note,:t) ON CONFLICT DO NOTHING",
                a=a,
                b=b,
                note=f.intro,
                t=now(),
            )
            if not waves:
                notice(db, [other["uid"]])
                return done(db, [other["uid"], uid], sent=True)
        recipients = [other]
        existing = rows(
            db,
            """SELECT c.id FROM live_chats c JOIN live_members a ON a.chat=c.id JOIN live_members b ON b.chat=c.id
   WHERE a.uid=:a AND b.uid=:b AND c.pair_key IS NOT NULL AND c.until_at IS NULL AND c.sandbox=:test""",
            a=uid,
            b=other["uid"],
            test=int(a.startswith("test:")),
        )
        if existing:
            return done(db, [uid, other["uid"]], id=existing[0]["id"])
        pair = ".".join(sorted([a, b]))
        present = rows(db, "SELECT expires FROM live_presence WHERE token=:k", k=b)
        require(present, "This guest just checked out.", 409)
        deadline = DAY + min(p["expires"], present[0]["expires"])
    else:
        require(
            f.title and f.audience in MATCH and matches(p["modes"], f.audience),
            "Choose a group name and a compatible availability.",
            422,
        )
        require(len(set(f.invites)) < f.capacity, "Increase the group size.", 422)
        for token in set(f.invites):
            person = peers.get(token)
            require(
                person and matches(person["modes"], f.audience),
                "A guest is no longer available.",
            )
            recipients.append(person)
    result = run(
        db,
        """INSERT INTO live_chats(id,pair_key,venue,owner_id,sandbox,title,about,avatar,audience,policy,capacity,created,until_at,touched)
 VALUES(:id,:pair,:v,:u,:test,:title,:about,:av,:a,:policy,:cap,:t,:until,:t) ON CONFLICT(pair_key) DO NOTHING""",
        id=cid,
        pair=pair,
        v=p["venue"],
        u=uid,
        test=int(p["token"].startswith("test:")),
        title="" if pair else f.title,
        about="" if pair else f.about,
        av=clean_image(f.avatar) if f.avatar and not pair else "",
        a=f.audience,
        policy=f.policy,
        cap=f.capacity,
        t=now(),
        until=deadline,
    )
    if not result.rowcount:
        existing = rows(db, "SELECT id FROM live_chats WHERE pair_key=:pair", pair=pair)
        return done(db, [uid], id=existing[0]["id"])
    add(db, dict(id=cid, serial_no=0), p, "joined")
    for r in recipients:
        add(db, dict(id=cid, serial_no=0), r, "joined" if pair else "invited")
    ids = [r["uid"] for r in recipients]
    notice(db, ids)
    return done(db, ids + [uid], id=cid)


def describe(c, members, uid, status, peers):
    direct = bool(c["pair_key"])
    me = members.get(uid)
    ids = joined(members, uid, peers, direct)
    other = next((m for i, m in members.items() if i != uid), {}) if direct else {}
    return dict(
        id=c["id"],
        direct=direct,
        title=other.get("nickname", c["title"]),
        about=c["about"],
        avatar=c["avatar"],
        status=status,
        testing=bool(c["sandbox"]),
        owner=uid == c["owner_id"],
        count=len(ids),
        capacity=c["capacity"],
        audience=c["audience"],
        policy=c["policy"],
        until=c["until_at"],
        kept=bool(me and me["keep"]),
        otherKept=bool(other.get("keep")),
        last=c["serial_no"] if status == "open" else 0,
        delivered=me["delivered"] if me else 0,
        unread=max(0, c["serial_no"] - me["seen"]) if status == "open" else 0,
        token=other.get("presence") if other.get("presence") in peers else None,
        requests=(
            sum(
                m["state"] == "requested" and m["presence"] in peers
                for m in members.values()
            )
            if uid == c["owner_id"]
            else 0
        ),
    )


@router.get("")
def inbox(identity=Depends(current), db=Depends(get_db)):
    uid = identity[0].id
    p, peers = context(db, identity)
    result = []
    for c in rows(
        db,
        """SELECT c.* FROM live_chats c LEFT JOIN live_members m ON c.id=m.chat AND m.uid=:u
 WHERE (c.until_at IS NULL OR c.until_at>:t) AND (m.uid IS NOT NULL OR (c.pair_key IS NULL AND c.venue=:v AND c.policy<>'private'))
 ORDER BY c.touched DESC""",
        u=uid,
        t=now(),
        v=p["venue"] if p else "",
    ):
        members = participants(db, c)
        status = allowed(db, c, members, uid, p, peers)
        if status:
            result.append(describe(c, members, uid, status, peers))
    return result


@router.get("/{cid}/messages")
def read(cid: str, before: int = 0, identity=Depends(current), db=Depends(get_db)):
    uid = identity[0].id
    c, m, status, p, peers = get_chat(db, identity, cid)
    require(status == "open", "Chat paused. Both people must choose Keep in touch.")
    me = m[uid]
    direct = bool(c["pair_key"])
    ids = joined(m, uid, peers, direct)
    people = [
        dict(
            handle=r["handle"],
            presence=r["presence"] if not direct and uid == c["owner_id"] else None,
            name=r["nickname"],
            mine=i == uid,
            typing=i != uid and r["typing"] > now(),
            state=r["state"],
            seen=r["seen"],
            delivered=r["delivered"],
        )
        for i, r in m.items()
        if i in ids
        or (
            i != uid
            and uid == c["owner_id"]
            and r["state"] in ("requested", "invited")
            and r["presence"] in peers
        )
    ]
    messages = rows(
        db,
        """SELECT num,author,kind,body,reply,stamp,edited,reactions FROM live_messages
  WHERE chat=:c AND num>=:first AND num<:end ORDER BY num DESC LIMIT 51""",
        c=cid,
        first=me["first_no"],
        end=before or c["serial_no"] + 1,
    )
    names = {r["handle"]: r["nickname"] for r in m.values()}
    for msg in messages:
        msg.update(
            name=names.get(msg["author"], "Former guest"),
            mine=msg["author"] == me["handle"],
            reactions=json.loads(msg["reactions"]),
        )
    return dict(
        chat=describe(c, m, uid, status, peers),
        members=people,
        items=list(reversed(messages[:50])),
        more=len(messages) > 50,
    )


@router.get("/{cid}/file/{num}")
def attachment(cid: str, num: int, identity=Depends(current), db=Depends(get_db)):
    c, m, status, _, _ = get_chat(db, identity, cid)
    require(status == "open" and num >= m[identity[0].id]["first_no"])
    files = rows(
        db,
        "SELECT attachment FROM live_messages WHERE chat=:c AND num=:n AND attachment<>''",
        c=cid,
        n=num,
    )
    require(files, "Attachment no longer available.", 404)
    return files[0]


class Send(Clean):
    kind: Literal["text", "photo", "gif", "voice"] = "text"
    body: str = Field("", max_length=2000)
    data: str = Field("", max_length=2100000)
    nonce: str = Field(min_length=8, max_length=80)
    reply: int = Field(0, ge=0, le=2147483647)


@router.post("/{cid}/send")
def send(
    cid: str, f: Send, request: Request, identity=Depends(current), db=Depends(get_db)
):
    uid = identity[0].id
    limit(db, request, "live-send-" + str(uid), 240)
    if f.kind != "text":
        limit(db, request, "live-attachment-" + str(uid), 24)
    c, m, status, p, peers = get_chat(db, identity, cid, True)
    require(status == "open", "Conversation paused.")
    me = m[uid]
    existing = rows(
        db,
        "SELECT num FROM live_messages WHERE chat=:c AND author=:a AND nonce=:n",
        c=cid,
        a=me["handle"],
        n=f.nonce,
    )
    if existing:
        return existing[0]
    require(
        not f.reply or me["first_no"] <= f.reply <= c["serial_no"],
        "Invalid reply.",
        422,
    )
    require(f.body or f.kind != "text", "Type a message.", 422)
    data = upload(f.data, f.kind) if f.kind != "text" else ""
    num = c["serial_no"] + 1
    run(
        db,
        "INSERT INTO live_messages(chat,num,author,nonce,kind,body,attachment,reply,stamp) VALUES(:c,:n,:a,:k,:type,:body,:data,:r,:t)",
        c=cid,
        n=num,
        a=me["handle"],
        k=f.nonce,
        type=f.kind,
        body=f.body,
        data=data,
        r=f.reply,
        t=now(),
    )
    run(
        db,
        "UPDATE live_chats SET serial_no=:n,touched=:t WHERE id=:c",
        c=cid,
        n=num,
        t=now(),
    )
    run(
        db,
        "UPDATE live_members SET seen=:n,delivered=:n,typing=0 WHERE chat=:c AND uid=:u",
        c=cid,
        n=num,
        u=uid,
    )
    ids = joined(m, uid, peers, bool(c["pair_key"]))
    notice(db, [i for i in ids if i != uid and m[i]["seen"] == num - 1])
    return done(db, ids, num=num)


class Change(Clean):
    op: Literal[
        "keep",
        "withdraw",
        "join",
        "approve",
        "remove",
        "invite",
        "leave",
        "close",
        "report",
        "block",
        "edit",
        "delete",
        "react",
        "typing",
        "read",
        "delivered",
    ]
    handle: str = Field("", max_length=48)
    num: int = Field(0, ge=0, le=2147483647)
    value: str = Field("", max_length=2000)


@router.post("/{cid}/change")
def change(
    cid: str, f: Change, request: Request, identity=Depends(current), db=Depends(get_db)
):
    uid = identity[0].id
    limit(db, request, "live-chat-" + str(uid), 1200)
    if f.op in ("report", "invite", "join"):
        limit(db, request, "live-group-" + str(uid), 36)
    c, m, status, p, peers = get_chat(db, identity, cid, True)
    ids = list(m)
    op = f.op
    me = m.get(uid)
    direct = bool(c["pair_key"])
    owner = c["owner_id"] == uid
    target = next((i for i, r in m.items() if r["handle"] == f.handle), None)
    if op in ("keep", "withdraw"):
        require(direct)
        val = int(op == "keep")
        run(
            db,
            "UPDATE live_members SET keep=:v WHERE chat=:c AND uid=:u",
            v=val,
            c=cid,
            u=uid,
        )
        if val and all(r["keep"] for i, r in m.items() if i != uid):
            run(db, "UPDATE live_chats SET until_at=NULL WHERE id=:c", c=cid)
        elif not val and c["until_at"] is None:
            run(db, "DELETE FROM live_chats WHERE id=:c", c=cid)
        elif val and not me["keep"]:
            notice(db, [i for i in ids if i != uid])
    elif op == "join":
        require(not direct and status in ("invite", "discover"))
        state = (
            "requested"
            if c["policy"] == "approval" and status != "invite"
            else "joined"
        )
        require(
            len(joined(m, uid, peers, False)) < c["capacity"],
            "This group is full.",
            409,
        )
        if me:
            run(
                db,
                "UPDATE live_members SET state='joined',first_no=:n,seen=:last,delivered=:last WHERE uid=:u AND chat=:c",
                n=c["serial_no"] + 1,
                last=c["serial_no"],
                u=uid,
                c=cid,
            )
        else:
            add(db, c, p, state)
        ids.append(uid)
        if state == "requested":
            notice(db, [c["owner_id"]])
    elif op in ("invite", "approve", "remove", "close"):
        require(not direct and owner and status == "open")
        if op == "close":
            run(db, "DELETE FROM live_chats WHERE id=:c", c=cid)
        elif op == "invite":
            other = peers.get(f.handle)
            require(
                other
                and other["uid"] not in m
                and matches(other["modes"], c["audience"]),
                "Guest unavailable or already invited.",
                409,
            )
            add(db, c, other, "invited")
            ids.append(other["uid"])
            notice(db, [other["uid"]])
        else:
            require(target and target != uid)
            if op == "approve":
                require(
                    m[target]["state"] == "requested" and m[target]["presence"] in peers
                )
                candidate = peers[m[target]["presence"]]
                guest = active(
                    db,
                    "p.*,lp.details,lp.birth",
                    " AND p.token=:k",
                    k=candidate["token"],
                )
                require(guest, "Guest unavailable.")
                visible = {
                    r["token"]: r for r in visible_peers(db, guest[0], photos=False)
                }
                require(
                    allowed(db, c, m, target, guest[0], visible) == "waiting",
                    "The group no longer matches this guest.",
                    409,
                )
                require(
                    len(joined(m, uid, peers, False)) < c["capacity"],
                    "Group full.",
                    409,
                )
                run(
                    db,
                    "UPDATE live_members SET state='joined',first_no=:n,seen=:last,delivered=:last WHERE chat=:c AND uid=:u",
                    c=cid,
                    u=target,
                    n=c["serial_no"] + 1,
                    last=c["serial_no"],
                )
                notice(db, [target])
            else:
                run(
                    db,
                    "UPDATE live_members SET state='removed' WHERE chat=:c AND uid=:u",
                    c=cid,
                    u=target,
                )
    elif op == "leave":
        require(not direct and not owner and me)
        run(
            db,
            "UPDATE live_members SET state='removed' WHERE chat=:c AND uid=:u",
            c=cid,
            u=uid,
        )
    elif op in ("report", "block"):
        evidence = c["title"]
        if f.num:
            require(status == "open" and f.num >= me["first_no"])
            evidence_row = rows(
                db,
                "SELECT body,kind,author FROM live_messages WHERE chat=:c AND num=:n",
                c=cid,
                n=f.num,
            )
            require(evidence_row)
            msg = evidence_row[0]
            target = next(
                (i for i, r in m.items() if r["handle"] == msg["author"]), None
            )
            evidence = msg["kind"] + " · " + msg["body"]
        elif direct:
            target = next(i for i in ids if i != uid)
        elif op == "report":
            target = c["owner_id"]
        else:
            require(status == "open")
        require(target and target != uid)
        if op == "report":
            require(f.value, "Add a reason for this report.", 422)
            run(
                db,
                "INSERT INTO live_flags(id,reporter,subject,chat,category,evidence,reason,stamp) VALUES(:id,:u,:v,:c,:k,:e,:r,:t)",
                id=key(),
                u=uid,
                v=target,
                c=cid,
                k="message" if f.num else "chat" if direct else "group",
                e=evidence,
                r=f.value[:500],
                t=now(),
            )
            run(
                db,
                "INSERT INTO live_actions VALUES('report',:a,:b,:n,:t) ON CONFLICT DO NOTHING",
                a=str(uid),
                b=str(target),
                n=f.value[:300],
                t=now(),
            )
        run(
            db,
            "INSERT INTO live_actions VALUES('block',:a,:b,'',:t) ON CONFLICT DO NOTHING",
            a=str(uid),
            b=str(target),
            t=now(),
        )
        if not direct and me:
            run(
                db,
                "UPDATE live_members SET state='removed' WHERE chat=:c AND uid=:u",
                c=cid,
                u=target if owner else uid,
            )
    else:
        require(status == "open")
        if op in ("read", "delivered"):
            require(f.num <= c["serial_no"])
            if me["seen" if op == "read" else "delivered"] >= f.num:
                return {"ok": True}
            run(
                db,
                "UPDATE live_members SET delivered=CASE WHEN delivered<:n THEN :n ELSE delivered END,seen=CASE WHEN seen<:s THEN :s ELSE seen END WHERE chat=:c AND uid=:u",
                n=f.num,
                s=f.num if op == "read" else 0,
                c=cid,
                u=uid,
            )
        elif op == "typing":
            run(
                db,
                "UPDATE live_members SET typing=:t WHERE chat=:c AND uid=:u",
                c=cid,
                u=uid,
                t=now() + 5,
            )
        else:
            msg = rows(
                db,
                "SELECT author,kind,reactions FROM live_messages WHERE chat=:c AND num=:n",
                c=cid,
                n=f.num,
            )
            require(
                msg and f.num >= me["first_no"] and msg[0]["kind"] != "deleted",
                "Message unavailable.",
                404,
            )
            item = msg[0]
            if op == "react":
                require(f.value in ("❤️", "👍", "😂", "🔥", "😮", "😢", "👏"))
                reactions = json.loads(item["reactions"])
                h = me["handle"]
                if reactions.get(h) == f.value:
                    del reactions[h]
                else:
                    reactions[h] = f.value
                run(
                    db,
                    "UPDATE live_messages SET reactions=:r WHERE chat=:c AND num=:n",
                    r=json.dumps(reactions),
                    c=cid,
                    n=f.num,
                )
            else:
                require(item["author"] == me["handle"])
                if op == "delete":
                    run(
                        db,
                        "UPDATE live_messages SET kind='deleted',body='',attachment='',reactions='{}' WHERE chat=:c AND num=:n",
                        c=cid,
                        n=f.num,
                    )
                else:
                    require(
                        item["kind"] == "text" and f.value, "Write a text message.", 422
                    )
                    run(
                        db,
                        "UPDATE live_messages SET body=:v,edited=1 WHERE chat=:c AND num=:n",
                        v=f.value,
                        c=cid,
                        n=f.num,
                    )
    return done(db, ids, ok=True)


def expire():
    with SessionLocal() as db:
        run(db, "DELETE FROM live_chats WHERE until_at<=:t", t=now())
        db.commit()


async def sweep(stop):
    import logging

    while not stop.is_set():
        try:
            await asyncio.to_thread(expire)
        except Exception:
            logging.getLogger(__name__).exception("Live expiry failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=300)
        except asyncio.TimeoutError:
            pass
