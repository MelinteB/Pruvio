"""Staging Live. GPS fixes are validated in memory and never persisted."""

import math, os, secrets, time
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import text
from app.db.database import get_db
from app.react_app.auth import current, limit


def private(response: Response):
    response.headers["Cache-Control"] = "private, no-store"


router = APIRouter(prefix="/api/v1/live", dependencies=[Depends(private)])


def now():
    return int(time.time())


def rows(db, sql, **params):
    return [dict(x) for x in db.execute(text(sql), params).mappings()]


def run(db, sql, **params):
    return db.execute(text(sql), params)


def require(cond, msg="Active check-in required", code=403):
    if not cond:
        raise HTTPException(code, msg)


def stage_testing():
    return os.getenv("PRUVS_PLATFORM_COMBINED_STAGING", "").strip().lower() == "true"


def key():
    return secrets.token_urlsafe(18)


class Clean(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, allow_inf_nan=False)


class Fix(Clean):
    lat: float = Field(ge=43, le=49)
    lon: float = Field(ge=20, le=30)
    accuracy: float = Field(gt=0, le=75)



from datetime import date
import base64
import json
from io import BytesIO
from PIL import Image, ImageOps

CONSENT_VERSION = "live-1"
Gender = Literal["", "Woman", "Man", "Nonbinary", "Other"]


class Profile(Clean):
    nickname: str = Field(min_length=2, max_length=32, pattern=r"^[\p{L}\p{N} .'-]+$")
    birth: date
    photo: str = Field(default="", max_length=600000)
    bio: str = Field(default="", max_length=180)
    interests: str = Field(default="", max_length=100)
    languages: str = Field(default="", max_length=80)
    instagram: str = Field(default="", pattern=r"^[a-zA-Z0-9._]{0,30}$")
    gender: Gender = ""
    show_gender: bool = False
    seeking: Gender = ""
    min_age: int = Field(default=18, ge=18, le=120)
    max_age: int = Field(default=120, ge=18, le=120)
    consent: Literal[True]
    preferences_consent: bool = False


def years(birth):
    today = date.today()
    return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))


def clean_image(data):
    try:
        raw = base64.b64decode(data.split(",", 1)[1], validate=True)
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as img:
            if min(img.size) < 128 or max(img.size) > 2048 or getattr(img, "is_animated", False):
                raise ValueError()
            square = ImageOps.fit(ImageOps.exif_transpose(img).convert("RGB"), (288, 288))
            square.info.clear()
            out = BytesIO()
            square.save(out, format="JPEG", quality=82)
            return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()
    except Exception:
        raise HTTPException(422, "Choose a clear, still photo at least 128 pixels across.") from None


def pause_chats(db, uid):
    run(db, """UPDATE live_chats SET until_at=:cut WHERE pair_key IS NOT NULL AND until_at>:cut
        AND id IN (SELECT chat FROM live_members WHERE uid=:uid
        AND presence IN (SELECT token FROM live_presence WHERE uid=:uid))""",uid=uid,cut=now()+86400)


def account_ok(user):
    return bool(user.is_email_verified and user.email and user.phone_number and
                user.phone_number.startswith("+") and user.phone_number[1:].isdigit()
                and 8 <= len(user.phone_number) <= 16)


def profile_row(db, uid, lock=False):
    suffix = " FOR UPDATE" if lock and db.get_bind().dialect.name == "postgresql" else ""
    found = rows(db, "SELECT * FROM live_profiles WHERE uid=:uid" + suffix, uid=uid)
    return found[0] if found else None


@router.get("/profile")
def get_profile(identity=Depends(current), db=Depends(get_db)):
    u = identity[0]
    row = profile_row(db, u.id)
    from app.live_instagram import configured
    result = dict(test_location=stage_testing(), instagram_available=configured(), eligible=account_ok(u), email_verified=bool(u.is_email_verified),
                  phone_verified=bool(u.is_phone_verified), phone_end=(u.phone_number or "")[-4:],
                  nickname=(u.name or u.username or "").split(" ")[0][:32], status="new")
    if row:
        result.update(json.loads(row["details"]), nickname=row["nickname"], birth=row["birth"],
                      status=row["status"], photo=row["photo"])
        if row["phone"] != u.phone_number or not account_ok(u):
            result["status"] = "recheck"
    return result


@router.post("/profile")
def submit(f: Profile, request: Request, identity=Depends(current), db=Depends(get_db)):
    user = identity[0]
    limit(db, request, "live-profile-" + str(user.id), 8)
    require(account_ok(user), "Verify your Core email and add a mobile number with country code.")
    require(18 <= years(f.birth) <= 120, "Live is for adults aged 18 and over.")
    require(f.min_age <= f.max_age, "Check the age range.", 422)
    require(not (f.gender or f.seeking) or f.preferences_consent, "Confirm use of optional preferences.")
    require(not f.instagram or (".." not in f.instagram and not f.instagram.startswith(".")
                                and not f.instagram.endswith(".")), "Invalid Instagram handle.", 422)
    previous = profile_row(db, user.id, lock=True)
    photo = clean_image(f.photo) if f.photo else (previous or {}).get("photo")
    require(photo, "Choose a profile photo.", 422)
    details = f.model_dump_json(exclude={"nickname","birth","photo","consent"})
    run(db, """INSERT INTO live_profiles(uid, revision, status, phone, birth, nickname, photo, details,
                  consent_version, consent_at) VALUES(:uid,:rev,'pending',:phone,:dob,:nickname,:photo,:info,:cv,:ts)
              ON CONFLICT(uid) DO UPDATE SET revision=excluded.revision,status='pending',
              phone=excluded.phone,birth=excluded.birth,nickname=excluded.nickname,photo=excluded.photo,
              details=excluded.details,consent_version=excluded.consent_version,consent_at=excluded.consent_at,
              reviewed_by=NULL,reviewed_at=NULL""", uid=user.id, rev=key(), phone=user.phone_number,
        dob=f.birth.isoformat(), nickname=f.nickname, photo=photo, info=details, cv=CONSENT_VERSION, ts=now())
    pause_chats(db,user.id)
    run(db, "DELETE FROM live_presence WHERE uid=:uid", uid=user.id)
    db.commit()
    return {"status": "pending"}


@router.post("/profile/delete")
def delete_profile(identity=Depends(current), db=Depends(get_db)):
    uid = identity[0].id
    run(db, "DELETE FROM live_actions WHERE kind='ig-link' AND actor=:actor", actor=str(uid))
    run(db, """DELETE FROM live_chats WHERE owner_id=:uid OR (pair_key IS NOT NULL AND
        id IN (SELECT chat FROM live_members WHERE uid=:uid))""",uid=uid)
    run(db, "DELETE FROM live_members WHERE uid=:uid",uid=uid)
    run(db, "DELETE FROM live_profiles WHERE uid=:uid", uid=uid)
    run(db, "DELETE FROM live_presence WHERE uid=:uid", uid=uid)
    db.commit()
    return {"ok": True}


def compatible(pref, other, age):
    return (pref["min_age"] <= age <= pref["max_age"] and
            (not pref["seeking"] or pref["seeking"] == other["gender"]))


def visible_peers(db, p, photos=True):
    mine_details = json.loads(p["details"])
    my_age = years(date.fromisoformat(p["birth"]))
    for r in peer_rows(db, p, photos):
        d = json.loads(r.pop("details"))
        age = years(date.fromisoformat(r.pop("birth")))
        if compatible(mine_details,d,age) and compatible(d,mine_details,my_age):
            r.update(age=age, bio=d["bio"], languages=d["languages"],
                     gender=d["gender"] if d["show_gender"] else "")
            yield r


class CheckIn(Clean):
    venue: str
    adult: bool
    share_instagram: bool = False
    modes: list[
        Literal["Meet", "Flirt", "Social", "Groups", "Invitations", "Networking"]
    ] = Field(min_length=1, max_length=3)


class Join(CheckIn, Fix):
    pass


class Suggest(Fix):
    name: str = Field(min_length=2, max_length=120)
    categories: str = Field(min_length=2, max_length=100)


def distance(v, f):
    return math.hypot(
        (v["lat"] - f.lat) * 111195,
        (v["lon"] - f.lon) * 111195 * math.cos(math.radians(f.lat)),
    )


# A signed-out, suspended or expired account never contributes to discovery.
ACTIVE = """ FROM live_presence p JOIN live_venues v ON p.venue=v.id
 JOIN pruvs_react_sessions s ON s.token_hash=p.sid AND s.user_id=p.uid
 JOIN users u ON u.id=p.uid JOIN live_profiles lp ON lp.uid=p.uid AND lp.phone=u.phone_number
 AND lp.status='active' AND u.is_email_verified AND u.email IS NOT NULL
 WHERE v.status='active' AND u.status='active' AND s.expires_at>CURRENT_TIMESTAMP
 AND p.expires>:ts AND (p.away IS NULL OR p.away>:cut)
 AND NOT EXISTS (SELECT 1 FROM live_actions WHERE kind='suspend' AND actor=CAST(p.uid AS TEXT)) """


def active(db, select, extra="", **params):
    t = now()
    return rows(db, "SELECT " + select + ACTIVE + extra, ts=t, cut=t - 300, **params)


def enrolled(identity=Depends(current), db=Depends(get_db)):
    u = identity[0]
    p = profile_row(db, u.id)
    require(account_ok(u) and p and p["status"] == "active" and p["phone"] == u.phone_number
            and not rows(db, "SELECT 1 FROM live_actions WHERE kind='suspend' AND actor=:u", u=str(u.id)),
            "Live access requires an approved profile.")


@router.get("/cities", dependencies=[Depends(enrolled)])
def cities(db=Depends(get_db)):
    return rows(db, """SELECT city, AVG(lat) AS lat, AVG(lon) AS lon, COUNT(*) AS venues
        FROM live_venues WHERE status='active' AND trim(city)<>''
        GROUP BY city ORDER BY COUNT(*) DESC, city""")


@router.get("/venues", dependencies=[Depends(enrolled)])
def venues(
    q: str = "",
    city: str = "",
    lat: float = 44.435,
    lon: float = 26.10,
    identity=Depends(current),
    db=Depends(get_db),
):
    require(
        math.isfinite(lat) and math.isfinite(lon) and len(q) <= 100 and len(city) <= 160,
        "Invalid search",
        422,
    )
    counts = {}
    for r in active(db, "p.venue,p.modes", " AND p.token NOT LIKE 'test:%'"):
        c = counts.setdefault(r["venue"], {})
        mode = r["modes"].split(",")[0]
        c[mode] = c.get(mode, 0) + 1
    data = rows(
        db,
        """SELECT id,name,city,address,lat,lon,categories,radius FROM live_venues
 WHERE status='active' AND (:city='' OR city=:city) AND lower(name||' '||city||' '||categories) LIKE lower(:q)
 ORDER BY ((lat-:a)*(lat-:a)*2+(lon-:b)*(lon-:b)),id LIMIT 100""",
        city=city,
        q="%" + q.strip() + "%",
        a=lat,
        b=lon,
    )
    return [dict(v, counts=counts.get(v["id"], {})) for v in data]


def mine(db, identity):
    return active(
        db,
        "p.*,lp.details,lp.birth,v.name,v.lat,v.lon,v.radius",
        " AND p.uid=:uid AND p.sid=:sid",
        uid=identity[0].id,
        sid=identity[1].token_hash,
    )


@router.post("/join")
def join(f: Join, request: Request, identity=Depends(current), db=Depends(get_db)):
    return check_in(f, request, identity, db, test=False)


@router.post("/test-join")
def test_join(f: CheckIn, request: Request, identity=Depends(current), db=Depends(get_db)):
    require(stage_testing(), "Venue simulation is only available on staging.")
    return check_in(f, request, identity, db, test=True)


def check_in(f, request, identity, db, *, test):
    uid = identity[0].id
    limit(db, request, "live-join-" + str(uid), 12)
    require(
        f.adult and len(set(f.modes)) == len(f.modes),
        "Confirm 18+ and select distinct intentions.",
    )
    require(
        not rows(
            db,
            "SELECT 1 FROM live_actions WHERE kind='suspend' AND actor=:u",
            u=str(uid),
        ),
        "Live access paused",
    )
    lock = " FOR UPDATE" if db.get_bind().dialect.name == "postgresql" else ""
    profile = profile_row(db, uid, lock=True)
    require(account_ok(identity[0]) and profile and profile["status"]=="active"
            and profile["phone"]==identity[0].phone_number, "Activate your Live profile first.")
    details = json.loads(profile["details"])
    v = rows(
        db,
        "SELECT * FROM live_venues WHERE status='active' AND id=:id" + lock,
        id=f.venue,
    )
    require(v, "This venue is no longer available. Choose another venue.", 404)
    if test:
        f = Join(**f.model_dump(), lat=v[0]["lat"], lon=v[0]["lon"], accuracy=1)
    require(
        f.accuracy <= v[0]["radius"] and distance(v[0], f) <= v[0]["radius"],
        "Move closer or improve GPS accuracy.",
    )
    pause_chats(db,uid)
    t = now()
    run(
        db,
        "DELETE FROM live_presence WHERE expires<=:ts OR away<=:cut",
        ts=t,
        cut=t - 300,
    )
    run(
        db,
        "DELETE FROM live_actions WHERE kind IN ('wave','decline') AND stamp<:cut",
        cut=t - 10800,
    )
    run(
        db,
        """INSERT INTO live_presence(uid,token,sid,venue,alias,interests,ig,modes,started,expires)
 VALUES(:u,:k,:s,:v,:a,:i,:ig,:m,:t,:e)
 ON CONFLICT(uid) DO UPDATE SET token=excluded.token,sid=excluded.sid,venue=excluded.venue,
 alias=excluded.alias,interests=excluded.interests,ig=excluded.ig,modes=excluded.modes,
 started=excluded.started,expires=excluded.expires,away=NULL""",
        u=uid,
        k=("test:" if test else "") + key(),
        s=identity[1].token_hash,
        v=f.venue,
        a=profile['nickname'],
        i=details['interests'],
        ig=details['instagram'] if f.share_instagram else '',
        m=",".join(f.modes),
        t=t,
        e=t + 3600,
    )
    db.commit()
    return {"ok": True}


@router.post("/leave")
def leave(identity=Depends(current), db=Depends(get_db)):
    pause_chats(db,identity[0].id)
    run(db, "DELETE FROM live_presence WHERE uid=:uid", uid=identity[0].id)
    db.commit()
    return {"ok": True}


@router.post("/confirm", dependencies=[Depends(enrolled)])
def confirm(f: Fix, renew: bool = False, identity=Depends(current), db=Depends(get_db)):
    own = mine(db, identity)
    require(own)
    p = own[0]
    require(not p["token"].startswith("test:"), "Check in again using GPS to leave test mode.")
    inside = f.accuracy <= p["radius"] and distance(p, f) <= p["radius"]
    expiry = (
        min(p["started"] + 10800, now() + 3600) if inside and renew else p["expires"]
    )
    run(
        db,
        "UPDATE live_presence SET away=:a,expires=:e WHERE token=:k",
        a=None if inside else p["away"] or now(),
        e=expiry,
        k=p["token"],
    )
    if renew and inside:
        run(db,"""UPDATE live_chats SET until_at=86400+(SELECT MIN(p.expires)
          FROM live_members m JOIN live_presence p ON p.token=m.presence WHERE m.chat=live_chats.id)
          WHERE pair_key IS NOT NULL AND until_at>:t AND id IN
          (SELECT chat FROM live_members WHERE presence=:token)
          AND 2=(SELECT COUNT(*) FROM live_members m JOIN live_presence p ON p.token=m.presence WHERE m.chat=live_chats.id)""",
          t=now(),token=p["token"])
    db.commit()
    return {"inside": inside}


def peer_rows(db, p, photos=True):
    return active(
        db,
        "p.uid,p.token,p.alias,p.interests,p.ig,p.modes,lp.birth,lp.details" + (",lp.photo" if photos else ""),
        """ AND p.venue=:venue AND p.uid<>:me AND p.away IS NULL
 AND (p.token LIKE 'test:%') = (:token LIKE 'test:%')
 AND EXISTS (SELECT 1 FROM live_presence mine WHERE mine.token=:token AND mine.away IS NULL AND mine.expires>:ts)
 AND NOT EXISTS(SELECT 1 FROM live_actions WHERE kind='block' AND
 ((actor=:a AND target=CAST(p.uid AS TEXT)) OR (target=:a AND actor=CAST(p.uid AS TEXT))))""",
        venue=p["venue"],
        me=p["uid"],
        token=p["token"],
        a=str(p["uid"]),
    )


@router.get("/room", dependencies=[Depends(enrolled)])
def room(identity=Depends(current), db=Depends(get_db)):
    own = mine(db, identity)
    if not own:
        return {"me": None, "people": []}
    p = own[0]
    from app.live_chat import matches
    people = []
    intros = {r['actor']:r['note'] for r in rows(db,"SELECT actor,note FROM live_actions WHERE kind='wave' AND target=:t",t=p['token'])}
    links = {
        (x["actor"], x["target"]): x["kind"]
        for x in rows(
            db, "SELECT * FROM live_actions WHERE actor=:k OR target=:k", k=p["token"]
        )
    }
    for r in visible_peers(db, p):
        a, b = p["token"], r["token"]
        sent = links.get((a, b))
        received = links.get((b, a))
        state = (
            "closed"
            if "decline" in (sent, received)
            else "connected"
            if sent and received
            else "sent"
            if sent
            else "incoming"
            if received
            else "new"
        )
        people.append(
            dict(
                token=b,
                alias=r["alias"], photo=r["photo"], age=r["age"], gender=r["gender"],
                bio=r["bio"], languages=r["languages"],
                interests=r["interests"],
                modes=r["modes"],
                state=state, can_chat=matches(p['modes'],r['modes']),
                intro=intros.get(b,'') if state=='incoming' else '',
                ig=r["ig"] if state == "connected" else "",
            )
        )
    return {
        "testing": p["token"].startswith("test:"),
        "me": {
            k: p[k]
            for k in ("venue", "name", "alias", "modes", "expires", "away", "started")
        },
        "people": people,
    }


class Action(Clean):
    target: str = Field(max_length=40)
    kind: Literal["block", "report", "wave", "decline"]
    note: str = Field(default="", max_length=300)


@router.post("/action", dependencies=[Depends(enrolled)])
def act(body: Action, request: Request, identity=Depends(current), db=Depends(get_db)):
    limit(db, request, "live-act-" + str(identity[0].id), 50)
    own = mine(db, identity)
    require(own)
    p = own[0]
    target = next((x for x in visible_peers(db, p) if x["token"] == body.target), None)
    require(target)
    a, b = p["token"], target["token"]
    if body.kind in ["block", "report"]:
        a, b = str(p["uid"]), str(target["uid"])
    else:
        require(
            not rows(
                db,
                "SELECT 1 FROM live_actions WHERE kind='decline' AND ((actor=:a AND target=:b) OR (actor=:b AND target=:a))",
                a=a,
                b=b,
            ),
            "Request closed",
        )
    run(
        db,
        "INSERT INTO live_actions VALUES(:k,:a,:b,:n,:t) ON CONFLICT DO NOTHING",
        k=body.kind,
        a=a,
        b=b,
        n=body.note,
        t=now(),
    )
    if body.kind == "report":
        run(
            db,
            "INSERT INTO live_actions VALUES('block',:a,:b,'',:t) ON CONFLICT DO NOTHING",
            a=a,
            b=b,
            t=now(),
        )
    db.commit()
    return {"ok": True}


@router.post("/suggest", dependencies=[Depends(enrolled)])
def suggest(
    body: Suggest, request: Request, identity=Depends(current), db=Depends(get_db)
):
    limit(db, request, "live-suggest-" + str(identity[0].id), 3)
    run(
        db,
        """INSERT INTO live_venues(id,name,city,lat,lon,categories,status,address,notes)
 VALUES(:id,:n,'',:lat,:lon,:c,'review','','Community suggestion. Verify public venue.')""",
        id="suggest-" + key(),
        n=body.name,
        lat=body.lat,
        lon=body.lon,
        c=body.categories,
    )
    db.commit()
    return {"ok": True}


from app.live_instagram import links
router.include_router(links)
