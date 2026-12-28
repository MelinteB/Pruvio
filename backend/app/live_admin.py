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
