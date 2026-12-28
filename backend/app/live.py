"""Staging Live. GPS fixes are validated in memory and never persisted."""

import math, secrets, time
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


def key():
    return secrets.token_urlsafe(18)


class Clean(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, allow_inf_nan=False)


class Fix(Clean):
    lat: float = Field(ge=43, le=49)
    lon: float = Field(ge=20, le=30)
    accuracy: float = Field(gt=0, le=75)


class Join(Fix):
    venue: str
    adult: bool
    alias: str = Field(min_length=2, max_length=32, pattern=r"^[\p{L}\p{N} .'-]+$")
    interests: str = Field(default="", max_length=100)
    ig: str = Field(default="", pattern=r"^[A-Za-z0-9._]{0,30}$")
    modes: list[
        Literal["Meet", "Flirt", "Social", "Groups", "Invitations", "Networking"]
    ] = Field(min_length=1, max_length=3)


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
 JOIN users u ON u.id=p.uid
 WHERE v.status='active' AND u.status='active' AND s.expires_at>CURRENT_TIMESTAMP
 AND p.expires>:ts AND (p.away IS NULL OR p.away>:cut)
 AND NOT EXISTS (SELECT 1 FROM live_actions WHERE kind='suspend' AND actor=CAST(p.uid AS TEXT)) """


def active(db, select, extra="", **params):
    t = now()
    return rows(db, "SELECT " + select + ACTIVE + extra, ts=t, cut=t - 300, **params)


@router.get("/venues")
def venues(
    q: str = "",
    lat: float = 44.435,
    lon: float = 26.10,
    identity=Depends(current),
    db=Depends(get_db),
):
    require(
        math.isfinite(lat) and math.isfinite(lon) and len(q) <= 100,
        "Invalid search",
        422,
    )
    counts = {}
    for r in active(db, "p.venue,p.modes"):
        c = counts.setdefault(r["venue"], {})
        mode = r["modes"].split(",")[0]
        c[mode] = c.get(mode, 0) + 1
    data = rows(
        db,
        """SELECT id,name,city,address,lat,lon,categories,radius FROM live_venues
 WHERE status='active' AND lower(name||' '||city||' '||categories) LIKE lower(:q)
 ORDER BY ((lat-:a)*(lat-:a)*2+(lon-:b)*(lon-:b)),id LIMIT 100""",
        q="%" + q.strip() + "%",
        a=lat,
        b=lon,
    )
    return [dict(v, counts=counts.get(v["id"], {})) for v in data]


def mine(db, identity):
    return active(
        db,
        "p.*,v.name,v.lat,v.lon,v.radius",
        " AND p.uid=:uid AND p.sid=:sid",
        uid=identity[0].id,
        sid=identity[1].token_hash,
    )


@router.post("/join")
def join(f: Join, request: Request, identity=Depends(current), db=Depends(get_db)):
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
    v = rows(
        db,
        "SELECT * FROM live_venues WHERE status='active' AND id=:id" + lock,
        id=f.venue,
    )
    require(
        v and f.accuracy <= v[0]["radius"] and distance(v[0], f) <= v[0]["radius"],
        "Move closer or improve GPS accuracy.",
    )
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
        k=key(),
        s=identity[1].token_hash,
        v=f.venue,
        a=f.alias,
        i=f.interests,
        ig=f.ig,
        m=",".join(f.modes),
        t=t,
        e=t + 3600,
    )
    db.commit()
    return {"ok": True}


@router.post("/leave")
def leave(identity=Depends(current), db=Depends(get_db)):
    run(db, "DELETE FROM live_presence WHERE uid=:uid", uid=identity[0].id)
    db.commit()
    return {"ok": True}


@router.post("/confirm")
def confirm(f: Fix, renew: bool = False, identity=Depends(current), db=Depends(get_db)):
    own = mine(db, identity)
    require(own)
    p = own[0]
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
    db.commit()
    return {"inside": inside}


def peers(db, p):
    return active(
        db,
        "p.uid,p.token,p.alias,p.interests,p.ig,p.modes",
        """ AND p.venue=:venue AND p.uid<>:me AND p.away IS NULL
 AND EXISTS (SELECT 1 FROM live_presence mine WHERE mine.token=:token AND mine.away IS NULL AND mine.expires>:ts)
 AND NOT EXISTS(SELECT 1 FROM live_actions WHERE kind='block' AND
 ((actor=:a AND target=CAST(p.uid AS TEXT)) OR (target=:a AND actor=CAST(p.uid AS TEXT))))""",
        venue=p["venue"],
        me=p["uid"],
        token=p["token"],
        a=str(p["uid"]),
    )


@router.get("/room")
def room(identity=Depends(current), db=Depends(get_db)):
    own = mine(db, identity)
    if not own:
        return {"me": None, "people": []}
    p = own[0]
    people = []
    links = {
        (x["actor"], x["target"]): x["kind"]
        for x in rows(
            db, "SELECT * FROM live_actions WHERE actor=:k OR target=:k", k=p["token"]
        )
    }
    for r in peers(db, p):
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
                alias=r["alias"],
                interests=r["interests"],
                modes=r["modes"],
                state=state,
                ig=r["ig"] if state == "connected" else "",
            )
        )
    return {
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


@router.post("/action")
def act(body: Action, request: Request, identity=Depends(current), db=Depends(get_db)):
    limit(db, request, "live-act-" + str(identity[0].id), 50)
    own = mine(db, identity)
    require(own)
    p = own[0]
    target = next((x for x in peers(db, p) if x["token"] == body.target), None)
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


@router.post("/suggest")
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
