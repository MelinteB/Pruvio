from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_production_entrypoint_preserves_database_separation_and_never_migrates_on_startup():
    code = (ROOT / 'app/platform_production.py').read_text(encoding='utf-8')
    assert 'APP_ENV' in code and 'production' in code
    assert 'DATABASE_URL' in code and 'BUSINESS_DATABASE_URL' in code
    assert 'PRUVS_PLATFORM_COMBINED_PRODUCTION' in code
    assert 'separate logical databases' in code
    assert 'app.mount("/business"' in code
    assert 'app.mount("/"' in code
    assert 'create_all' not in code
    assert 'alembic' not in code.lower()
    assert 'MerchantStorePlace.__table__.create' not in code


def test_combined_production_routes_business_to_its_separate_database():
    config = (ROOT / 'business/config.py').read_text(encoding='utf-8')
    assert "combined_production = os.getenv('PRUVS_PLATFORM_COMBINED_PRODUCTION'" in config
    assert "db_url = os.environ.get('BUSINESS_DATABASE_URL'" in config


import pytest


@pytest.mark.parametrize('database,missing_column', [('pruvs_business',False), ('wrong_database',False), ('pruvs_business',True)])
def test_mounted_core_startup_and_shutdown(monkeypatch,database,missing_column):
    import runpy
    import sys
    from contextlib import asynccontextmanager, nullcontext
    from types import SimpleNamespace
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    events = []

    @asynccontextmanager
    async def lifecycle(app):
        events.append('start')
        yield
        events.append('stop')

    monkeypatch.setenv('APP_ENV', 'production')
    monkeypatch.setenv('DATABASE_URL', 'postgresql://test@localhost/core')
    monkeypatch.setenv('BUSINESS_DATABASE_URL', 'postgresql://test@localhost/business')
    monkeypatch.setenv('PRUVS_PLATFORM_COMBINED_PRODUCTION','true')
    monkeypatch.setenv('PRUVS_BUSINESS_SERVE_UI','false')
    monkeypatch.setitem(sys.modules,'app.react_main',SimpleNamespace(app=FastAPI(lifespan=lifecycle)))
    monkeypatch.setitem(sys.modules,'business.main',SimpleNamespace(app=FastAPI()))
    monkeypatch.setitem(sys.modules,'business.ui_host',SimpleNamespace(mount_business_ui=lambda *args,**kwargs:None))
    # Exercise the production schema gate without connecting to a real database.
    import sqlalchemy
    connection=SimpleNamespace(scalar=lambda statement:database)
    table=SimpleNamespace(columns={'id':object()})
    db=SimpleNamespace(Base=SimpleNamespace(metadata=SimpleNamespace(tables={'guard_table':table})),
                       engine=lambda:SimpleNamespace(connect=lambda:nullcontext(connection)))
    monkeypatch.setitem(sys.modules,'business.db',db)
    monkeypatch.setattr(sqlalchemy,'inspect',lambda connection:SimpleNamespace(
        has_table=lambda name,schema:True,
        get_columns=lambda name,schema:[] if missing_column else [{'name':'id'}]))
    module = runpy.run_path(str(ROOT/'app/platform_production.py'))
    if database!='pruvs_business' or missing_column:
        with pytest.raises(RuntimeError,match='Unexpected production Business database|Production Business migration missing schema'):
            with TestClient(module['app']):
                pass
        assert events==[]
    else:
        with TestClient(module['app']):
            assert events == ['start']
        assert events == ['start','stop']
    routes=[route.path for route in module['app'].routes]
    assert '/business-admin' in routes and '/business-admin/' in routes
    assert routes.index('/business-admin') < next(i for i,route in enumerate(module['app'].routes) if getattr(route,'name',None)=='pruvs-core')
    normalize = module['postgres_database']
    assert normalize('postgresql://core@db/one') == normalize('postgresql+psycopg://merchant@DB:5432/one')
