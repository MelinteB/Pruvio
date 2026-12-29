import base64, json, wave
from io import BytesIO
from types import SimpleNamespace
from pathlib import Path
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from PIL import Image
from app import live, live_chat
from app.live_admin import router, require_platform_admin
from app.models.react_session import ReactRateLimit
from app.models.push_notification import PushEvent


@pytest.fixture
def api(monkeypatch):
    import importlib, pkgutil
    from app import models

    for module in pkgutil.iter_modules(models.__path__):
        importlib.import_module("app.models." + module.name)
    monkeypatch.setenv("PRUVS_PLATFORM_COMBINED_STAGING", "true")
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    ReactRateLimit.__table__.create(engine)
    PushEvent.__table__.create(engine)
    with engine.begin() as conn:
        conn.connection.executescript(
            "CREATE TABLE users(id integer primary key,status text,phone_number text,is_email_verified boolean,email text); CREATE TABLE pruvs_react_sessions(token_hash text,user_id integer,expires_at timestamp);"
            + "".join(
                (Path(__file__).parents[1] / "migrations" / name).read_text()
                for name in ["live.sql", "live_profiles.sql", "live_chat.sql"]
            )
        )
        for uid in range(1, 6):
            phone = "+4070000000" + str(uid)
            conn.exec_driver_sql(
                "INSERT INTO users VALUES(?,'active',?,true,'x@y.ro')", (uid, phone)
            )
            conn.exec_driver_sql(
                "INSERT INTO pruvs_react_sessions VALUES(?,?,'2099-01-01')",
                (str(uid), uid),
            )
            conn.exec_driver_sql(
                "INSERT INTO live_profiles(uid,revision,status,phone,birth,nickname,photo,details,consent_version,consent_at) VALUES(?,?,'active',?,'1990-01-01',?,'avatar',?,'1',1)",
                (
                    uid,
                    str(uid),
                    phone,
                    "Guest" + str(uid),
                    live.Profile(
                        nickname="guest", birth="1990-01-01", consent=True
                    ).model_dump_json(),
                ),
            )
        conn.exec_driver_sql(
            "INSERT INTO live_venues(id,name,city,address,lat,lon,categories,status,notes) VALUES('a','Club','Town','',44.43,26.1,'club','active','')"
        )
    app = FastAPI()
    for r in (live.router, live_chat.router, router):
        app.include_router(r)

    def db():
        with Session(engine) as d:
            yield d

    def auth(request: Request):
        u = request.headers["uid"]
        return SimpleNamespace(
            id=int(u),
            phone_number="+4070000000" + u,
            is_email_verified=True,
            is_phone_verified=True,
            name="Test",
            email="x@y.ro",
        ), SimpleNamespace(token_hash=u)

    app.dependency_overrides[live.get_db] = db
    app.dependency_overrides[live.current] = auth
    client = TestClient(app)

    def call(uid, path, body=None, status=200):
        path = "/api/v1/live/" + path if not path.startswith("/") else path
        res = client.request(
            "POST" if body is not None else "GET",
            path,
            headers={"uid": str(uid)},
            json=body,
        )
        assert res.status_code == status, (path, res.text[:250])
        return res.json()

    for uid in range(1, 6):
        call(
            uid,
            "test-join" if uid != 5 else "join",
            dict(
                venue="a",
                adult=True,
                modes=["Networking" if uid == 4 else "Social"],
                lat=44.43,
                lon=26.1,
                accuracy=4,
            ),
        )
    call.app = app
    return call


def peer(api, a, b):
    return next(
        r["token"] for r in api(a, "room")["people"] if r["alias"] == "Guest" + str(b)
    )


def pair(api):
    api(1, "chat/create", dict(target=peer(api, 1, 2), intro="Hello!"))
    assert api(2, "chat") == []
    return "chat/" + api(2, "chat/create", dict(target=peer(api, 2, 1)))["id"]


def test_mutual(api):
    api(1, "chat/create", dict(target=peer(api, 1, 4)), 403)
    chat = pair(api)
    send = chat + "/send"
    read = chat + "/messages"
    change = chat + "/change"
    api(3, read, status=403)
    for _ in range(2):
        assert api(1, send, dict(body="hello", nonce="12345678"))["num"] == 1
    assert api(2, "chat")[0]["unread"] == 1
    api(2, change, dict(op="read", num=1))
    api(2, change, dict(op="edit", num=1, value="oops"), 403)
    api(1, change, dict(op="edit", num=1, value="edited"))
    api(2, change, dict(op="react", num=1, value="😂"))
    assert api(1, read)["items"][0]["reactions"]
    api(1, change, dict(op="keep"))
    api(1, "leave", {})
    assert api(2, "chat")[0]["status"] == "paused"
    api(2, read, status=403)
    api(2, send, dict(body="pause", nonce="12345679"), 403)
    api(2, change, dict(op="keep"))
    api(2, "leave", {})
    assert api(1, "chat")[0]["until"] is None
    api(1, send, dict(body="again", nonce="12345680", reply=1))
    api(2, change, dict(op="report", num=2, value="Spam"))
    api(1, read, status=403)
    api(2, "/v1/admin/live/chat-flags", status=401)
    api.app.dependency_overrides[require_platform_admin] = lambda: SimpleNamespace(
        id="staff"
    )
    assert api(1, "/v1/admin/live/chat-flags")[0]["evidence"] == "text · again"


def test_expiry(api, monkeypatch):
    chat = pair(api)
    api(2, "leave", {})
    t = live.now()
    monkeypatch.setattr(live_chat, "now", lambda: t + 86401)
    api(1, chat + "/change", dict(op="keep"), 404)
    assert not api(1, "chat")


def test_groups(api):
    chat = (
        "chat/"
        + api(1, "chat/create", dict(title="Dancing", policy="approval", capacity=2))[
            "id"
        ]
    )
    assert not api(5, "chat") and not api(4, "chat")
    api(2, chat + "/change", dict(op="join"))
    api(2, chat + "/messages", status=403)
    guest = next(m for m in api(1, chat + "/messages")["members"] if not m["mine"])
    api(1, chat + "/change", dict(op="approve", handle=guest["handle"]))
    api(2, chat + "/send", dict(body="here", nonce="nonce123"))
    api(3, chat + "/change", dict(op="join"), 409)
    api(1, chat + "/change", dict(op="remove", handle=guest["handle"]))
    api(2, chat + "/messages", status=403)
    chat = (
        "chat/"
        + api(
            1,
            "chat/create",
            dict(title="Dinner", policy="private", invites=[peer(api, 1, 2)]),
        )["id"]
    )
    api(3, chat + "/change", dict(op="join"), 403)
    api(2, chat + "/change", dict(op="join"))
    api(2, "leave", {})
    api(2, chat + "/messages", status=403)


def test_media(api):
    chat = pair(api)
    for i, kind in enumerate(("photo", "gif", "voice"), 1):
        out = BytesIO()
        if kind == "voice":
            with wave.open(out, "wb") as w:
                w.setparams((1, 2, 16000, 0, "NONE", ""))
                w.writeframes(bytes(32000))
        else:
            Image.new("RGB", (140, 140)).save(
                out, "JPEG" if kind == "photo" else "GIF", comment=b"private"
            )
        data = "data:;base64," + base64.b64encode(out.getvalue()).decode()
        api(1, chat + "/send", dict(kind=kind, nonce="attachment" + str(i), data=data))
        file = chat + "/file/" + str(i)
        assert b"private" not in base64.b64decode(
            api(2, file)["attachment"].split(",")[1]
        )
        api(3, file, status=403)
        api(1, chat + "/change", dict(op="delete", num=i))
        api(2, file, status=404)
