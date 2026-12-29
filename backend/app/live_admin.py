from typing import Literal
from fastapi import APIRouter, Depends
from pydantic import Field
from business.pilot_enrollment_v0612 import require_platform_admin
from app.db.database import get_db
from app.live import private, Clean, now, require, run, rows, key

router = APIRouter(
    prefix="/v1/admin/live",
    dependencies=[Depends(private), Depends(require_platform_admin)],
)


@router.get("")
def directory(q: str = "", status: str = "", offset: int = 0, db=Depends(get_db)):
    where = """ FROM live_venues WHERE (:s='' OR status=:s)
 AND lower(id||' '||name||' '||city||' '||categories||' '||notes) LIKE lower(:q)"""
    params = dict(s=status, q="%" + q[:120] + "%")
    return dict(
        count=rows(db, "SELECT count(*) AS n" + where, **params)[0]["n"],
        venues=rows(
            db,
            "SELECT *"
            + where
            + " ORDER BY CASE WHEN id LIKE 'audit-%' THEN 0 WHEN notes<>'' THEN 1 ELSE 2 END,name,id LIMIT 40 OFFSET :o",
            o=max(offset, 0),
            **params,
        ),
        reports=rows(
            db,
            """SELECT actor,target,note,stamp,EXISTS(SELECT 1 FROM live_actions s WHERE s.kind='suspend' AND s.actor=r.target) AS suspended FROM live_actions r WHERE kind='report' ORDER BY stamp DESC LIMIT 100""",
        ),
    )


class Venue(Clean):
    id: str = ""
    revision: int = 0
    name: str = Field(max_length=180)
    city: str = Field(max_length=120)
    address: str = Field(max_length=250)
    categories: str = Field(min_length=1, max_length=160)
    lat: float | None = Field(default=None, ge=43, le=49)
    lon: float | None = Field(default=None, ge=20, le=30)
    status: Literal["active", "review", "merged", "closed", "seasonal"]
    notes: str = Field(default="", max_length=1500)
    radius: int = Field(default=75, ge=10, le=150)
    instagram: str = Field(default="", pattern=r"^[A-Za-z0-9._]{0,30}$")
    merchant: str = Field(default="", max_length=80)


@router.post("")
def save(f: Venue, staff=Depends(require_platform_admin), db=Depends(get_db)):
    if f.status == "active":
        require(
            f.name and f.lat and f.lon, "Confirm public venue name and coordinates", 422
        )
    data = f.model_dump(exclude={"revision", "id"})
    if f.id:
        cols = ",".join(f"{k}=:{k}" for k in data)
        updated = run(
            db,
            f"UPDATE live_venues SET {cols}, revision=revision+1 WHERE id=:i AND revision=:rev",
            **data,
            i=f.id,
            rev=f.revision,
        )
        require(updated.rowcount == 1, "Venue changed. Reload first.", 409)
        run(db, "DELETE FROM live_presence WHERE venue=:id", id=f.id)
        vid = f.id
    else:
        vid = "manual-" + key()
        run(
            db,
            f"INSERT INTO live_venues(id,{','.join(data)}) VALUES(:i,:{',:'.join(data)})",
            i=vid,
            **data,
        )
    run(
        db,
        "INSERT INTO live_actions VALUES('edit',:actor,:k,:note,:t)",
        actor=str(staff.id),
        k=key(),
        note=vid + " " + f.status,
        t=now(),
    )
    db.commit()
    return {"id": vid}


@router.post("/moderate")
def moderate(uid: int, suspend: bool, db=Depends(get_db)):
    u = str(uid)
    require(
        rows(db, "SELECT 1 FROM live_actions WHERE kind='report' AND target=:u", u=u),
        "No report",
        404,
    )
    if suspend:
        run(
            db,
            "INSERT INTO live_actions VALUES('suspend',:u,'','',:t) ON CONFLICT DO NOTHING",
            u=u,
            t=now(),
        )
        run(db, "DELETE FROM live_presence WHERE uid=:uid", uid=uid)
    else:
        run(db, "DELETE FROM live_actions WHERE kind='suspend' AND actor=:u", u=u)
    db.commit()
    return {"ok": True}

# Restricted to the platform team. The queue never exposes meeting preferences.
import json
from app.live import years
from datetime import date


@router.get("/profiles")
def queue(db=Depends(get_db)):
    pending = rows(db, """SELECT p.revision,p.nickname,p.photo,p.birth,p.phone,p.details,
                          u.is_phone_verified FROM live_profiles p JOIN users u ON p.uid=u.id
                          WHERE p.status='pending' AND p.phone=u.phone_number AND u.is_email_verified
                          ORDER BY p.consent_at LIMIT 12""")
    for item in pending:
        details = json.loads(item.pop("details"))
        item.update(age=years(date.fromisoformat(item.pop("birth"))),
                    bio=details["bio"],interests=details["interests"],languages=details["languages"])
        if item["is_phone_verified"]:
            item["phone"] = "Already verified"
    return pending


class Review(Clean):
    revision: str
    approve: bool
    adult_checked: bool = False
    phone_checked: bool = False
    photo_checked: bool = False


@router.post("/profiles")
def decide(f: Review, staff=Depends(require_platform_admin), db=Depends(get_db)):
    require(not f.approve or (f.adult_checked and f.phone_checked and f.photo_checked),
            "Complete all checks before approving.",422)
    result = run(db, """UPDATE live_profiles SET status=:decision,reviewed_by=:staff,reviewed_at=:ts
                      WHERE revision=:revision AND status='pending' AND EXISTS (
                      SELECT 1 FROM users u WHERE u.id=live_profiles.uid AND u.is_email_verified
                      AND u.phone_number=live_profiles.phone AND u.status='active')""",
                 decision="active" if f.approve else "rejected", staff=str(staff.id),
                 ts=now(), revision=f.revision)
    require(result.rowcount==1, "Application changed. Reload the queue.",409)
    db.commit()
    return {"ok": True}


@router.get("/chat-flags")
def flags(db=Depends(get_db)):
    return rows(db, """SELECT id,subject,reporter,category,evidence,reason,stamp
        FROM live_flags WHERE resolved=0 ORDER BY stamp DESC LIMIT 100""")


@router.post("/chat-flags")
def resolve_flag(id: str, close: bool=False, db=Depends(get_db)):
    item = rows(db,"SELECT * FROM live_flags WHERE id=:id AND resolved=0",id=id)
    require(item,"Report already handled.",409)
    if close:
        require(item[0]["category"] == "group")
        run(db,"DELETE FROM live_chats WHERE id=:c AND pair_key IS NULL",c=item[0]["chat"])
    run(db,"UPDATE live_flags SET resolved=1 WHERE id=:id",id=id)
    db.commit()
    return {"ok":True}
