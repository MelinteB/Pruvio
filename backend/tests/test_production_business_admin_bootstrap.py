"""Verify the explicit bootstrap gates without connecting to a database."""
import importlib.util
import sys
import types
from pathlib import Path
import pytest

@pytest.fixture
def module(monkeypatch):
    fake=types.ModuleType("apply_business_0643_production")
    fake.parsed_url=lambda *_: pytest.fail("unexpected database access")
    fake.open_connection=lambda *_: pytest.fail("unexpected database connection")
    monkeypatch.setitem(sys.modules, fake.__name__, fake)
    path=Path(__file__).resolve().parents[1]/"scripts"/"provision_production_business_admin.py"
    spec=importlib.util.spec_from_file_location("production_admin_bootstrap_test",path)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    for name in ("PRUVS_PROD_ADMIN_BOOTSTRAP_ENABLED","PRUVS_PROD_ADMIN_EMAIL",
                 "PRUVS_PROD_ADMIN_PASSWORD","APP_ENV","PRUVS_PLATFORM_COMBINED_STAGING"):
        monkeypatch.delenv(name, raising=False)
    return m

def test_disabled(module,capsys):
    module.run()
    assert "disabled" in capsys.readouterr().out

def test_staging_refused(module,monkeypatch,capsys):
    monkeypatch.setenv("PRUVS_PROD_ADMIN_BOOTSTRAP_ENABLED","true")
    monkeypatch.setenv("APP_ENV","production")
    monkeypatch.setenv("PRUVS_PLATFORM_COMBINED_STAGING","true")
    module.run()
    assert "not production" in capsys.readouterr().out

def test_missing_email(module,monkeypatch,capsys):
    monkeypatch.setenv("PRUVS_PROD_ADMIN_BOOTSTRAP_ENABLED","true")
    monkeypatch.setenv("APP_ENV","production")
    module.run()
    assert "invalid email" in capsys.readouterr().out

def test_short_password(module,monkeypatch,capsys):
    monkeypatch.setenv("PRUVS_PROD_ADMIN_BOOTSTRAP_ENABLED","true")
    monkeypatch.setenv("APP_ENV","production")
    monkeypatch.setenv("PRUVS_PROD_ADMIN_EMAIL","admin@example.test")
    monkeypatch.setenv("PRUVS_PROD_ADMIN_PASSWORD","short")
    module.run()
    assert "20–128" in capsys.readouterr().out
