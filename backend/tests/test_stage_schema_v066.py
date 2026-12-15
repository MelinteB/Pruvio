"""Isolated schema readiness tests with in-memory SQLite; never touch staging or production."""
from itertools import product

import pytest
from sqlalchemy import create_engine,text
from business.schema_readiness import check_schema

def test_reports_unmigrated_schema():
    engine=create_engine('sqlite://')
    with engine.begin() as conn:
        conn.execute(text('CREATE TABLE loyalty_promotions (id TEXT)'))
    assert check_schema(engine)=={'campaign_media':False,'campaign_media_registry':False,'customer_codes':False,'discount_reconciliation':False,'program_scoped_pilot_approval':False,'campaign_ai_widgets':False}

def test_detects_additive_campaign_media_without_claim_code_table():
    engine=create_engine('sqlite://')
    with engine.begin() as conn:
        conn.execute(text('CREATE TABLE loyalty_promotions (id TEXT, media_url TEXT, media_type TEXT, media_alt TEXT)'))
    assert check_schema(engine)=={'campaign_media':True,'campaign_media_registry':False,'customer_codes':False,'discount_reconciliation':False,'program_scoped_pilot_approval':False,'campaign_ai_widgets':False}

def test_detects_campaign_media_and_customer_codes():
    engine=create_engine('sqlite://')
    with engine.begin() as conn:
        conn.execute(text('CREATE TABLE loyalty_promotions (id TEXT, media_url TEXT, media_type TEXT, media_alt TEXT)'))
        conn.execute(text('CREATE TABLE loyalty_customer_claim_codes_v12 (claim_id TEXT)'))
    assert check_schema(engine)=={'campaign_media':True,'campaign_media_registry':False,'customer_codes':True,'discount_reconciliation':False,'program_scoped_pilot_approval':False,'campaign_ai_widgets':False}


def test_reports_empty_schema():
    engine = create_engine('sqlite://')
    try:
        assert check_schema(engine) == {
            'campaign_media': False,
            'campaign_media_registry': False,
            'customer_codes': False,
            'discount_reconciliation': False,
            'program_scoped_pilot_approval': False,
            'campaign_ai_widgets': False,
        }
    finally:
        engine.dispose()


@pytest.mark.parametrize('present', list(product((False, True), repeat=3)))
def test_campaign_ai_widgets_require_all_three_tables(present):
    tables = (
        'merchant_campaign_ai_profiles_v0727',
        'merchant_campaign_ai_edits_v0727',
        'merchant_campaign_widget_usage_v0727',
    )
    engine = create_engine('sqlite://')
    try:
        with engine.begin() as conn:
            conn.execute(text('CREATE TABLE loyalty_promotions (id TEXT)'))
            for table, exists in zip(tables, present):
                if exists:
                    conn.execute(text(f'CREATE TABLE {table} (id TEXT)'))
        assert check_schema(engine)['campaign_ai_widgets'] is all(present)
    finally:
        engine.dispose()


def test_detects_complete_staging_schema():
    from business.db import Base
    # Register the current release's models, including all additive migrations.
    from business import models, models_v12, models_v067, models_v0726, models_v0727
    from business import media_assets_v0725

    engine = create_engine('sqlite://')
    try:
        Base.metadata.create_all(engine)
        assert check_schema(engine) == {
            'campaign_media': True,
            'campaign_media_registry': True,
            'customer_codes': True,
            'discount_reconciliation': True,
            'program_scoped_pilot_approval': True,
            'campaign_ai_widgets': True,
        }
    finally:
        engine.dispose()


def _core_checkout_migration_module():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / "scripts" / "apply_staging_core_checkout_migration.py"
    spec = importlib.util.spec_from_file_location("core_staging_checkout_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_core_checkout_migration_refuses_other_databases_and_roles(monkeypatch):
    module = _core_checkout_migration_module()
    root = "postgresql://pruvs_core_stage@dpg-dacoe2rm8hqs73binaq0-a"
    assert module.checked_url(root + "/pruvs_core_staging", app=True).database == module.DATABASE
    for url in (root + "/pruvio", root + "/pruvs_business_staging",
                "postgresql://pruvs_core_stage@other/pruvs_core_staging",
                "postgresql://pruvio@dpg-dacoe2rm8hqs73binaq0-a/pruvs_core_staging"):
        with pytest.raises(RuntimeError):
            module.checked_url(url, app=True)
    monkeypatch.setenv("PRUVS_PLATFORM_COMBINED_STAGING", "true")
    monkeypatch.setenv("PRUVS_PLATFORM_COMBINED_PRODUCTION", "true")
    monkeypatch.setattr(module, "connect", lambda *_: pytest.fail("unexpected database connection"))
    with pytest.raises(RuntimeError, match="outside combined staging"):
        module.run()


def test_staging_checkout_migration_is_additive_and_runs_before_business():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    ddl = (root / "migrations/c1_checkout_attempts_20261210.sql").read_text()
    assert "CREATE TABLE IF NOT EXISTS pruvs_checkout_attempts" in ddl
    assert "REFERENCES users(id) ON DELETE CASCADE" in ddl
    assert "attempt_key VARCHAR(64) NOT NULL UNIQUE" in ddl
    startup = (root / "scripts/apply_staging_business_migrations.py").read_text()
    assert startup.index("    migrate_core_checkout()") < startup.index("    engine, business_role, using_temporary_owner = _database_engine()")

def test_core_staging_logo_schema_checks_and_migration_is_additive():
    module = _core_checkout_migration_module()

    class Result:
        def __init__(self, value):
            self.value = value

        def fetchone(self):
            return self.value

    class Connection:
        def __init__(self, column, grant=True):
            self.column = column
            self.grant = grant

        def execute(self, query, params=None):
            if "information_schema.columns" in query:
                return Result(self.column)
            if "has_column_privilege" in query:
                return Result((self.grant,))
            assert "SELECT logo_data" in query
            return Result(None)

    assert not module.logo_ready(Connection(None))
    assert module.logo_ready(Connection(("text", "YES")))
    module.verify_logo(Connection(("text", "YES")))
    with pytest.raises(RuntimeError, match="missing"):
        module.verify_logo(Connection(None))
    with pytest.raises(RuntimeError, match="incompatible"):
        module.logo_ready(Connection(("integer", "YES")))
    with pytest.raises(RuntimeError, match="grants"):
        module.verify_logo(Connection(("text", "YES"), False))
    assert "ADD COLUMN IF NOT EXISTS logo_data TEXT" in module.LOGO_DDL.read_text()
