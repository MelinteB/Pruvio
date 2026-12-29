from pathlib import Path
from types import SimpleNamespace
import gzip, json
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app import live
from app.live_admin import router, require_platform_admin
from app.models.react_session import ReactRateLimit

root = Path(__file__).resolve().parents[1] / "migrations"


def test_seed():
    data = json.loads(gzip.decompress((root / "live-ro.json.gz").read_bytes()))
    assert len(data) == 12410
    assert sum(v[5] == "merged" for v in data.values()) == 2
    assert all(v[0] and v[2] and v[3] for v in data.values() if v[5] == "active")
    assert all(v[5] == "review" for k, v in data.items() if k.startswith("audit-"))


def test_visibility(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    ReactRateLimit.__table__.create(engine)
    with engine.begin() as c:
        c.connection.executescript(
            "CREATE TABLE users(id integer primary key,status text,phone_number text,is_email_verified boolean,is_phone_verified boolean,email text); CREATE TABLE pruvs_react_sessions(token_hash text,user_id integer,expires_at timestamp);"
            + (root / "live.sql").read_text()
            + (root / "live_profiles.sql").read_text()
            + (root / "live_chat.sql").read_text()
        )
        for i in [1, 2, 3]:
            c.exec_driver_sql("insert into users values(?,'active',?,true,false,'demo@example.org')", (i, '+4070000000'+str(i)))
            c.exec_driver_sql(
                "insert into pruvs_react_sessions values(?,?,'2099-01-01')", (str(i), i)
            )
        for k in ["a", "b"]:
            c.exec_driver_sql(
                "insert into live_venues(id,name,city,lat,lon,categories,status,address,notes) values(?,'Club','Town',44.43,26.1,'club','active','','')",
                (k,),
            )
    app = FastAPI()
    from app import live_instagram as ig
    app.include_router(ig.hooks)
    app.include_router(live.router)
    app.include_router(router)

    def db():
        with Session(engine) as d:
            yield d

    def auth(request: Request):
        uid = request.headers["uid"]
        return SimpleNamespace(id=int(uid),phone_number='+4070000000'+uid,is_phone_verified=False,is_email_verified=True,email='demo@example.org',name='Demo'), SimpleNamespace(token_hash=uid)

    app.dependency_overrides[live.get_db] = db
    app.dependency_overrides[live.current] = auth
    client = TestClient(app)

    def get(i):
        return client.get("/api/v1/live/room", headers={"uid": str(i)}).json()

    def post(i, path, **body):
        return client.post("/api/v1/live/" + path, headers={"uid": str(i)}, json=body)

    body = dict(
        lat=44.43,
        lon=26.10,
        accuracy=10,
        alias="Secret",
        share_instagram=True,
        adult=True,
        modes=["Meet", "Social"],
    )
    from io import BytesIO
    from PIL import Image
    import base64
    stream = BytesIO()
    Image.new("RGB",(160,160)).save(stream,format="JPEG")
    pic = 'data:image/jpeg;base64,'+base64.b64encode(stream.getvalue()).decode()
    import hmac
    opt=dict(username='demo',consent=True)
    assert post(1,'instagram/start',**opt).status_code==503
    with monkeypatch.context() as mp:
        for setting in ('USERNAME','ACCOUNT_ID','APP_SECRET','ACCESS_TOKEN','VERIFY_TOKEN'):
            mp.setenv('PRUVS_LIVE_IG_'+setting,'100')
        assert post(1,'instagram/start',username='demo',consent=False).status_code==403
        code=post(1,'instagram/start',**opt).json()['code']
        event=dict(sender={'id':'200'},recipient={'id':'100'},message={'text':code})
        payload=json.dumps(dict(object='instagram',entry=[dict(id='100',messaging=[event])])).encode()
        endpoint='/hooks/live-instagram'
        assert client.get(endpoint+'?hub.mode=subscribe&hub.verify_token=100&hub.challenge=abc').text=='abc'
        assert client.post(endpoint,content=payload).status_code==403
        sig=hmac.new(b'100',payload,'sha256').hexdigest()
        assert client.post(endpoint,content=payload,headers={'x-hub-signature-256':'sha256='+sig}).is_success
        assert post(2,'instagram/preview',**opt).status_code==409
        import httpx
        from contextlib import contextmanager
        def graph(*args,**kwargs):
            return httpx.Response(200,request=httpx.Request("GET",args[0]),json={"username":"demo","profile_pic":"https://s.cdninstagram.com/photo"})
        @contextmanager
        def photo(*args,**kwargs):
            yield httpx.Response(200,request=httpx.Request(*args),content=stream.getvalue())
        mp.setattr(ig.httpx,'get',graph)
        mp.setattr(ig.httpx,'stream',photo)
        assert post(1,'instagram/preview',**opt).json()['photo'].startswith('data:image/jpeg')
        assert post(1,'instagram/preview',**opt).status_code==409
    profile=dict(nickname='Secret',birth='1990-10-10',photo=pic,consent=True)
    assert post(1,'join',venue='a',**body).status_code==403
    assert post(1,'profile',**dict(profile,birth='2020-01-01')).status_code==403
    assert post(1,'profile',**dict(profile,photo='invalid')).status_code==422
    assert post(1,'profile',**dict(profile,gender='Woman')).status_code==403
    assert client.get('/v1/admin/live/profiles').status_code in (401,403)
    assert client.get('/api/v1/live/venues',headers={'uid':'1'}).status_code==403
    for i in (1,2,3):
        data=dict(profile,instagram="private") if i!=3 else profile
        assert post(i,'profile',**data).is_success
        assert client.get('/api/v1/live/venues',headers={'uid':str(i)}).status_code==403
        assert post(i,'join',venue='a',**body).status_code==403
    app.dependency_overrides[require_platform_admin]=lambda:SimpleNamespace(id="reviewer")
    queue=client.get('/v1/admin/live/profiles').json()
    assert len(queue)==3
    for item in queue:
        review=dict(revision=item['revision'],approve=True)
        assert client.post('/v1/admin/live/profiles',json=review).status_code==422
        review.update(adult_checked=True,phone_checked=True,photo_checked=True)
        assert client.post('/v1/admin/live/profiles',json=review).is_success
        assert client.post('/v1/admin/live/profiles',json=review).status_code==409
    del app.dependency_overrides[require_platform_admin]
    assert post(1, "join", venue="a", **dict(body, lat=45)).status_code == 403
    assert post(1, "join", venue="a", **dict(body, adult=False)).status_code == 403
    for i in [1, 2]:
        assert post(i, "join", venue="a", **body).status_code == 200
    assert not get(3)["people"]
    vs = client.get("/api/v1/live/venues", headers={"uid": "3"})
    assert (
        "Secret" not in vs.text
        and "private" not in vs.text
        and vs.json()[0]["counts"] == {"Meet": 2}
    )
    assert post(3, "join", venue="b", **body).is_success
    assert not get(3)["people"]
    client_headers = {"uid":"3"}
    with engine.begin() as conn:
        conn.exec_driver_sql("UPDATE live_venues SET city='Iași' WHERE id='b'")
    assert len(client.get('/api/v1/live/cities',headers=client_headers).json()) == 2
    filtered = client.get('/api/v1/live/venues',params={'city':'Iași'},headers=client_headers)
    assert [v['id'] for v in filtered.json()] == ['b']
    test_args = dict(venue='a',adult=True,modes=['Meet'])
    with monkeypatch.context() as mp:
        mp.setenv("PRUVS_PLATFORM_COMBINED_STAGING","false")
        assert post(3,'test-join',**test_args).status_code==403
        mp.setenv("PRUVS_PLATFORM_COMBINED_STAGING","true")
        assert post(3,'test-join',**test_args).is_success
        assert get(3)['testing'] and not get(3)['people']
        assert len(get(1)['people'])==1
        assert client.get('/api/v1/live/venues',headers=client_headers).json()[0]['counts']=={'Meet':2}
        assert post(3,'confirm',**body).status_code==403
        assert post(2,'test-join',**test_args).is_success
        assert len(get(3)['people'])==1 and not get(1)['people']
        assert post(2,'join',venue='a',**body).is_success
        assert post(3,'join',venue='b',**body).is_success
        assert not get(3)['testing']
    peer = get(1)["people"][0]
    assert peer['photo'].startswith('data:image/jpeg') and peer['age']>=18
    assert not {'birth','phone','seeking','uid','details'} & peer.keys()
    assert not peer["ig"]
    assert post(3, "action", kind="wave", target=peer["token"]).status_code == 403
    assert post(1, "action", kind="wave", target=peer["token"]).is_success
    assert not get(2)["people"][0]["ig"]
    assert post(
        2, "action", kind="wave", target=get(2)["people"][0]["token"]
    ).is_success
    assert get(1)["people"][0]["ig"] == "private"
    assert post(1, "action", kind="block", target=peer["token"]).is_success
    assert not get(1)["people"] and not get(2)["people"]
    assert post(3, "join", venue="a", **body).is_success
    assert len(get(3)["people"]) == 2
    assert post(3,'profile/delete').is_success and client.get('/api/v1/live/room',headers={'uid':'3'}).status_code==403
    assert post(3,'join',venue='a',**body).status_code==403
    assert client.get('/api/v1/live/profile',headers={'uid':'3'}).json()['status']=='new'
    assert client.get("/v1/admin/live").status_code in (401, 403)
    app.dependency_overrides[require_platform_admin] = lambda: SimpleNamespace(
        id="operator"
    )
    row = client.get("/v1/admin/live").json()["venues"][0]
    assert client.post("/v1/admin/live", json=row).is_success
    assert client.post("/v1/admin/live", json=row).status_code == 409
    t = live.now()
    monkeypatch.setattr(live, "now", lambda: t + 3601)
    assert get(2)["me"] is None
