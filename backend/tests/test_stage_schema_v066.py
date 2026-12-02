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
