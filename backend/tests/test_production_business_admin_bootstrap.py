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


class BootstrapConnection:
    """Record SQL and parameters; no connection to a real database."""
    def __init__(self, existing=None, alias_in_use=False):
        self.existing=existing
        self.alias_in_use=alias_in_use
        self.calls=[]
    def transaction(self):
        from contextlib import nullcontext
        return nullcontext()
    def execute(self, query, params=()):
        from types import SimpleNamespace
        self.calls.append((query,params))
        result=None
        if query.startswith("SELECT current_database"):
            result=("pruvs_business",)
        elif query.startswith("SELECT pg_try_advisory"):
            result=(True,)
        elif "WHERE s.role='platform_admin'" in query:
            result=self.existing
        elif query.startswith("SELECT 1 FROM public.merchant_staff"):
            result=(1,) if self.alias_in_use else None
        return SimpleNamespace(fetchone=lambda:result)

def test_first_admin_can_share_public_email_without_touching_merchant(module):
    from argon2 import PasswordHasher
    conn=BootstrapConnection()
    email='merchant@example.test'
    password='independent-test-admin-password'
    assert module.provision(conn,email,password)=='created'
    alias=module.admin_identity_email(email)
    writes=[(q,p) for q,p in conn.calls if q.startswith(('INSERT','UPDATE','DELETE'))]
    assert len(writes)==2
    assert writes[0][0].startswith('INSERT INTO public.merchants')
    query,params=writes[1]
    assert "'platform_admin',TRUE" in query
    assert params[2]==alias and params[2]!=email
    assert PasswordHasher().verify(params[3],password)
    assert not any(email in p for q,p in conn.calls)

def test_existing_admin_password_and_role_unchanged(module):
    email='admin@example.test'
    conn=BootstrapConnection(existing=(email,True,'active','admin-id'))
    assert module.provision(conn,email,'unused-test-password')=='existing_matching_active'
    writes=[(q,p) for q,p in conn.calls if q.startswith(('INSERT','UPDATE','DELETE'))]
    assert writes==[("UPDATE public.merchant_staff SET email=%s WHERE id=%s AND role='platform_admin'",(module.admin_identity_email(email),'admin-id'))]
    second=BootstrapConnection(existing=(module.admin_identity_email(email),True,'active','admin-id'))
    assert module.provision(second,email,'unused-test-password')=='existing_matching_active'
    assert not any(q.startswith(('INSERT','UPDATE','DELETE')) for q,p in second.calls)

def test_bootstrap_refuses_second_admin_or_reserved_identity_collision(module):
    for conn,expected in [(BootstrapConnection(existing=('other@example.test',True,'active','other-id')),'existing_admin'),
                          (BootstrapConnection(alias_in_use=True),'internal_identity_conflict')]:
        assert module.provision(conn,'admin@example.test','unused-test-password')==expected
        assert not any(q.startswith(('INSERT','UPDATE','DELETE')) for q,p in conn.calls)
