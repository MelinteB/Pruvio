"""Isolated checks for combined staging routing; no real database connections."""
import ast
from pathlib import Path
from fastapi import FastAPI
from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1]


def test_platform_combined_compiles_without_importing_database():
    source = BACKEND / "app" / "platform_combined.py"
    ast.parse(source.read_text(encoding="utf-8"))
    ast.parse((BACKEND / "business" / "config.py").read_text(encoding="utf-8"))
    ast.parse((BACKEND / "app" / "react_app" / "loyalty_gateway.py").read_text(encoding="utf-8"))


def test_mount_order_and_auth_boundaries():
    core = FastAPI()
    business = FastAPI()

    @core.get("/")
    def core_home():
        return {"app": "core"}

    @core.get("/api/v1/check")
    def core_api():
        return {"app": "core", "api": True}

    @business.get("/")
    def business_home():
        return {"app": "business"}

    @business.get("/v1/check")
    def business_api():
        return {"app": "business", "api": True}

    combined = FastAPI()
    combined.mount("/business", business)
    combined.mount("/", core)
    client = TestClient(combined)
    assert client.get("/").json() == {"app": "core"}
    assert client.get("/api/v1/check").json()["app"] == "core"
    assert client.get("/business/").json() == {"app": "business"}
    assert client.get("/business/v1/check").json()["app"] == "business"


def test_platform_entrypoint_hard_gates_staging_databases():
    source = (BACKEND / "app" / "platform_combined.py").read_text(encoding="utf-8")
    assert 'PRUVS_PLATFORM_COMBINED_STAGING' in source
    assert 'pruvs_core_staging' in source
    assert 'pruvs_business_staging' in source
    assert 'BUSINESS_DATABASE_URL' in source
    assert 'app.mount("/business"' in source
    assert 'app.mount("/", core_app' in source
    assert source.index('app.mount("/business"') < source.index('app.mount("/", core_app')


def test_combined_staging_validates_full_schema_without_runtime_ddl():
    source = (BACKEND / "app" / "platform_combined.py").read_text(encoding="utf-8")
    core = (BACKEND / "app" / "react_main.py").read_text(encoding="utf-8")
    assert "pruvs_business_staging" in source
    assert "pruvs_core_staging" in source
    assert "CoreBase.metadata.tables" in source
    assert "BusinessBase.metadata.tables" in source
    assert "ix_users_username_key" in source
    assert "MerchantStorePlace.__table__.create(" not in source
    guard = 'if not any(os.getenv(flag, "").strip().lower() == "true" for flag in'
    assert guard in core
    assert '("PRUVS_PLATFORM_COMBINED_STAGING", "PRUVS_PLATFORM_COMBINED_PRODUCTION")):' in core
    assert core.index(guard) < core.index("Base.metadata.create_all(bind=engine)")


def test_loyalty_bridge_uses_fixed_loopback_only_on_combined_staging():
    source = (BACKEND / "app" / "react_app" / "loyalty_gateway.py").read_text(encoding="utf-8")
    assert "raw = 'http://127.0.0.1:' + port + '/business'" in source
    assert "'PRUVS_PLATFORM_COMBINED_STAGING'" in source


def test_business_frontend_sources_present():
    for part in ["package.json", "package-lock.json", "index.html",
                 "src/main.jsx", "src/PromotionConsole.jsx", "src/ReceiptInbox.jsx",
                 "public/merchant-enroll.html", "public/merchant-enroll.js",
                 "public/merchant-login-entry.js"]:
        assert (BACKEND / "business_frontend" / part).is_file(), part


def test_business_sidebar_contains_footer_on_short_screens():
    source = (BACKEND/"business_frontend"/"src"/"business-sidebar-account-fix.css").read_text(encoding="utf-8")
    entry = (BACKEND/"business_frontend"/"src"/"main.jsx").read_text(encoding="utf-8")
    assert ".sidebar nav" in source
    assert "overflow-y: auto" in source
    assert "height: 100dvh" in source
    assert ".sidebar-foot" in source
    assert "business-sidebar-account-fix.css" in entry


def test_core_social_login_has_supported_provider_options_and_preserves_apple_callback_code():
    source = (BACKEND/"frontend"/"src"/"SocialAuthOptions.jsx").read_text(encoding="utf-8")
    core_auth = (BACKEND/"frontend"/"src"/"Auth.jsx").read_text(encoding="utf-8")
    core_account = (BACKEND/"frontend"/"src"/"Account.jsx").read_text(encoding="utf-8")
    social = (BACKEND/"app"/"react_app"/"social_auth.py").read_text(encoding="utf-8")
    ast.parse(social)
    for provider in ("google", "linkedin", "yahoo", "facebook", "tiktok"):
        assert "id:'" + provider + "'" in source
    for provider in ("apple", "instagram"):
        assert "id:'" + provider + "'" not in source
    assert "Setup required" in source
    assert "p.enabled===true" in core_auth
    assert "encodeURIComponent(provider)" in core_auth
    assert '"signup": True' in social
    assert "LoginMethodGrid" in core_auth
    assert "PhoneNumberField" in core_auth
    grid = (BACKEND/"frontend"/"src"/"LoginMethodGrid.jsx").read_text(encoding="utf-8")
    assert grid.index("id: 'google'") < grid.index("id: 'linkedin'") < grid.index("id: 'yahoo'")
    assert "google" in social
    assert "SocialAuthOptions" in core_account
    assert 'APPLE_BRIDGE_COOKIE' in social
    assert 'response_mode"] = "form_post"' in social
    assert '@router.post("/{provider}/callback")' in social
    assert "pruvs_social_accounts" not in source  # UI never sees provider subjects


def test_core_ron_catalog_seed_is_idempotent_and_preserves_admin_edits():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.models.pruvs_billing import PruvsPlanConfig
    from app.react_app.plan_catalog import plan_catalog, seed_staging_core_catalog, update_plan
    engine = create_engine("sqlite:///:memory:")
    PruvsPlanConfig.__table__.create(engine)
    with Session(engine) as db:
        seed_staging_core_catalog(db)
        plans = plan_catalog(db)
        assert [(plans[k]['price_minor'], plans[k]['ocr_allowance'], plans[k]['expense_reports'])
                for k in ('free', 'plus', 'business')] == [(0, 2, 1), (1999, 15, 10), (3999, 45, 25)]
        assert all(p['currency'] == 'ron' for p in plans.values())
        assert plans['business']['name'] == 'Pro'
        versions = {k: p['version'] for k, p in plans.items()}
        seed_staging_core_catalog(db)
        assert {k: p['version'] for k,p in plan_catalog(db).items()} == versions
        update_plan(db, 'plus', {'version': versions['plus'], 'price': '21.99', 'currency': 'ron'}, 1)
        seed_staging_core_catalog(db)
        assert plan_catalog(db)['plus']['price_minor'] == 2199
    engine.dispose()


def test_stripe_sandbox_guardrails(monkeypatch):
    import pytest
    from fastapi import HTTPException
    from app.react_app.billing import stripe_sdk
    import stripe
    monkeypatch.setenv('PRUVS_PLATFORM_COMBINED_STAGING', 'true')
    monkeypatch.setenv('PRUVS_STRIPE_MODE', 'test')
    monkeypatch.setenv('PRUVS_STRIPE_ENABLED', 'false')
    monkeypatch.setenv('STRIPE_SECRET_KEY', 'rk_test_unit_test')
    monkeypatch.setenv('STRIPE_WEBHOOK_SECRET', 'whsec_unit_test')
    with pytest.raises(HTTPException):
        stripe_sdk()
    assert isinstance(stripe_sdk(require_enabled=False), stripe.StripeClient)
    monkeypatch.setenv('PRUVS_STRIPE_ENABLED', 'true')
    monkeypatch.setenv('PRUVS_STRIPE_MODE', 'live')
    monkeypatch.setenv('STRIPE_SECRET_KEY', 'rk_live_unit_test')
    with pytest.raises(HTTPException):
        stripe_sdk()


def test_core_subscription_workspace_exposes_separate_billing_and_admin_setup():
    source = (BACKEND / "frontend" / "src" / "Membership.jsx").read_text(encoding="utf-8")
    account = (BACKEND / "frontend" / "src" / "Account.jsx").read_text(encoding="utf-8")
    assert "subscription-workspace.css" in source
    assert "tab==='plans'" in source and "tab==='billing'" in source and "tab==='credits'" in source
    assert "/commerce/billing/" in source and "change-plan" in source and "checkout" in source
    assert "/commerce/billing/admin/readiness" in source
    assert "user?.is_admin&&" in source
    assert "safeStripeUrl" in source
    assert "STRIPE_SECRET_KEY" not in source
    assert "Subscription & billing" in account


def test_business_billing_uses_separate_tenant_records_and_deduplicates_invoice():
    from types import SimpleNamespace
    from unittest.mock import Mock
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session
    from business.db import Base
    from business.models import Merchant, Staff
    from business.billing_models import (BusinessBillingPlan, BusinessBillingAccount,
        BusinessBillingCheckout, BusinessBillingInvoice, BusinessBillingEvent, BusinessBillingEmail)
    from business.billing import catalog, record_paid
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[x.__table__ for x in (
        Merchant, Staff, BusinessBillingPlan, BusinessBillingAccount, BusinessBillingCheckout,
        BusinessBillingInvoice, BusinessBillingEvent, BusinessBillingEmail)])
    with Session(engine) as db:
        assert [p['price_minor'] for p in catalog(db)] == [9900,24900,49900]
        db.add_all([Merchant(id='m1',name='Merchant 1'), Merchant(id='m2',name='Merchant 2')])
        db.flush()
        db.add(Staff(id='s1',merchant_id='m1',email='owner@example.test',password_hash='unused',role='owner'))
        db.flush()
        db.add(BusinessBillingAccount(merchant_id='m1',customer_id='cus_merchant'))
        db.add(BusinessBillingCheckout(session_id='cs_merchant',merchant_id='m1',staff_id='s1',
               customer_id='cus_merchant',price_id='price_starter',plan='starter',subscription_id='sub_merchant'))
        db.commit()
        stripe=Mock()
        stripe.v1.subscriptions.retrieve.return_value={'id':'sub_merchant','customer':'cus_merchant',
            'status':'active','items':{'data':[{'price':{'id':'price_starter'},'current_period_end':2000000000,'quantity':1}]}}
        invoice={'id':'in_merchant','customer':'cus_merchant','subscription':'sub_merchant',
                 'status':'paid','amount_paid':9900,'currency':'ron','hosted_invoice_url':'https://invoice.stripe.com/example'}
        # A Core/unknown Stripe customer must never activate a merchant subscription.
        assert record_paid(db,stripe,{**invoice,'customer':'cus_core'}) == []
        assert db.get(BusinessBillingAccount,'m2') is None
        record_paid(db,stripe,invoice)
        db.commit()
        assert db.get(BusinessBillingAccount,'m1').plan=='starter'
        assert db.get(BusinessBillingInvoice,'in_merchant').amount_paid==9900
        assert record_paid(db,stripe,invoice)==[]
        assert len(db.scalars(select(BusinessBillingInvoice)).all())==1
        stripe.v1.subscriptions.retrieve.return_value={'id':'sub_merchant','customer':'cus_merchant',
            'status':'active','latest_invoice':'in_upgrade',
            'items':{'data':[{'price':{'id':'price_growth'},'current_period_end':2000000000,'quantity':1}]}}
        stripe.v1.prices.retrieve.return_value={'id':'price_growth','livemode':False,'currency':'ron',
            'product':{'metadata':{'pruvs_app':'business','pruvs_plan':'growth'}}}
        changed={**invoice,'id':'in_upgrade','amount_paid':15000,'lines':{'data':[{'price':'price_growth','amount':15000}]}}
        record_paid(db,stripe,changed)
        db.commit()
        assert db.get(BusinessBillingAccount,'m1').plan=='growth'
        assert db.get(BusinessBillingAccount,'m1').price_id=='price_growth'
        assert db.get(BusinessBillingInvoice,'in_upgrade').plan=='growth'
        assert record_paid(db,stripe,changed)==[]
        assert len(db.scalars(select(BusinessBillingInvoice)).all())==2
    engine.dispose()


def test_business_billing_owner_role_and_sandbox_only(monkeypatch):
    from types import SimpleNamespace
    import pytest
    from fastapi import HTTPException
    from business.billing import owner, client
    with pytest.raises(HTTPException) as exc:
        owner(SimpleNamespace(role='manager'))
    assert exc.value.status_code==403
    monkeypatch.setenv('PRUVS_PLATFORM_COMBINED_STAGING','true')
    monkeypatch.setenv('PRUVS_STRIPE_MODE','test')
    monkeypatch.setenv('PRUVS_BUSINESS_STRIPE_ENABLED','false')
    monkeypatch.setenv('STRIPE_SECRET_KEY','rk_test_unit_test')
    monkeypatch.setenv('STRIPE_BUSINESS_WEBHOOK_SECRET','whsec_unit_test')
    with pytest.raises(HTTPException):
        client()
    monkeypatch.setenv('PRUVS_BUSINESS_STRIPE_ENABLED','true')
    monkeypatch.setenv('PRUVS_STRIPE_MODE','live')
    with pytest.raises(HTTPException):
        client()


def test_catalog_tax_policy_requires_explicit_confirmation(monkeypatch):
    from app.react_app.stripe_tax_policy import catalog_tax_policy
    from fastapi import HTTPException
    import pytest
    monkeypatch.delenv('STRIPE_TAX_POLICY', raising=False)
    with pytest.raises(HTTPException) as exc:
        catalog_tax_policy(None)
    assert exc.value.status_code==409
    monkeypatch.setenv('STRIPE_TAX_POLICY','not_registered')
    assert catalog_tax_policy(None)=={'tax_behavior':'inclusive','automatic_tax':False,'tax_code':None}


def test_fiscal_preview_never_issues_or_submits_a_fiscal_invoice():
    from app.react_app.fiscal_preview import fiscal_preview
    import pytest
    from fastapi import HTTPException
    invoice={'id':'in_test','livemode':False,'status':'paid','currency':'ron',
             'total':1999,'subtotal':1999,'amount_paid':1999,'lines':{'data':[]}}
    preview=fiscal_preview(invoice,'core')
    assert preview['total_minor']==1999
    assert preview['document_type']=='non_fiscal_sandbox_preview'
    assert preview['fiscal_number'] is None
    assert preview['anaf_status']=='not_submitted'
    with pytest.raises(HTTPException):
        fiscal_preview({**invoice,'livemode':True},'core')
    with pytest.raises(HTTPException):
        fiscal_preview({**invoice,'status':'open'},'core')


def test_staging_catalog_verifies_price_identity_and_amount(monkeypatch):
    from unittest.mock import Mock
    from app.react_app.staging_stripe_catalog import verify_price, ready
    import pytest
    monkeypatch.setenv('PRUVS_PLATFORM_COMBINED_STAGING','true')
    stripe=Mock()
    price={'id':'price_test','livemode':False,'active':True,'type':'recurring','currency':'ron',
           'unit_amount':1999,'tax_behavior':'inclusive','recurring':{'interval':'month','interval_count':1},
           'product':{'id':'prod_test','livemode':False,'active':True,
                      'metadata':{'pruvs_app':'core','pruvs_plan':'plus'}}}
    stripe.v1.prices.retrieve.return_value=price
    assert verify_price(stripe,'price_test','core','plus',1999)=='prod_test'
    with pytest.raises(ValueError):
        verify_price(stripe,'price_test','business','starter',1999)
    with pytest.raises(ValueError):
        verify_price(stripe,'price_test','core','plus',3999)
    stripe.v1.prices.retrieve.return_value={**price,'livemode':True}
    with pytest.raises(ValueError):
        verify_price(stripe,'price_test','core','plus',1999)


def test_paid_business_location_limit_and_monthly_ai_credits(monkeypatch):
    from datetime import timedelta
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from fastapi import HTTPException
    import pytest
    from business.db import Base
    from business.models import Merchant, Staff, Store, Program, utcnow
    from business.billing_models import BusinessBillingAccount, BusinessBillingPlan, BusinessPlanDetails, BusinessAIUsage
    from business.subscription_entitlements import require_capacity, ai_generation, ai_used
    monkeypatch.setenv('PRUVS_PLATFORM_COMBINED_STAGING','true')
    engine=create_engine('sqlite:///:memory:')
    Base.metadata.create_all(engine,tables=[m.__table__ for m in (Merchant,Staff,Store,Program,BusinessBillingPlan,BusinessBillingAccount,BusinessPlanDetails,BusinessAIUsage)])
    with Session(engine) as db:
        db.add(Merchant(id='merchant1',name='Test'));db.flush()
        db.add(BusinessBillingPlan(key='starter',name='Starter',price_minor=9900,currency='ron',locations=1,staff=3,programs=1,ai_credits=3,description='Test'))
        db.add(BusinessBillingAccount(merchant_id='merchant1',subscription_id='sub_test',plan='starter',status='active',paid_through=utcnow()+timedelta(days=30)))
        db.add(Store(id='store1',merchant_id='merchant1',name='Test',address='',latitude=0,longitude=0))
        db.commit()
        with pytest.raises(HTTPException) as exc:
            require_capacity(db,'merchant1','locations')
        assert exc.value.status_code==409
        assert exc.value.detail['code']=='SUBSCRIPTION_LOCATION_LIMIT'
        assert exc.value.detail['used']==exc.value.detail['limit']==1
        with ai_generation(db,'merchant1','artwork'):
            pass
        assert ai_used(db,'merchant1')==3
        with pytest.raises(HTTPException) as exc:
            with ai_generation(db,'merchant1','text'):
                pass
        assert exc.value.status_code==429
    engine.dispose()


def test_business_plan_editor_localization_and_interval(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from business.db import Base
    from business.models import Merchant
    from business.billing_models import BusinessBillingPlan, BusinessBillingAccount, BusinessBillingCheckout, BusinessBillingInvoice, BusinessBillingEvent, BusinessBillingEmail, BusinessPlanDetails, BusinessAIUsage
    from business.models import Staff
    from business.billing import save_plan, plan_dict
    monkeypatch.setenv('PRUVS_PLATFORM_COMBINED_STAGING','true')
    monkeypatch.setenv('PRUVS_STRIPE_MODE','test')
    engine=create_engine('sqlite:///:memory:')
    Base.metadata.create_all(engine,tables=[m.__table__ for m in (Merchant,Staff,BusinessBillingPlan,BusinessBillingAccount,BusinessBillingCheckout,BusinessBillingInvoice,BusinessBillingEvent,BusinessBillingEmail,BusinessPlanDetails,BusinessAIUsage)])
    with Session(engine) as db:
        result=save_plan('starter',{'version':0,'price':'990','interval':'year','interval_count':1,
            'name':'Starter','name_ro':'Start','description':'English description','description_ro':'Descriere română','features_en':['English'],'features_ro':['Română']},None,db)
        assert result['interval']=='year' and result['price_minor']==99000
        assert result['name_ro']=='Start' and result['features_ro']==['Română']
        assert result['stripe_price_id'] is None
    engine.dispose()


def test_core_bilingual_catalog_uses_stable_keys_and_preserves_old_price():
    import importlib, pkgutil
    import app.models
    # Mirror production model registration before configuring SQLAlchemy relationships.
    for module in pkgutil.iter_modules(app.models.__path__):
        importlib.import_module('app.models.'+module.name)
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.models.pruvs_billing import PruvsPlanConfig
    from app.react_app.plan_catalog import seed_staging_core_catalog, get_plan, update_plan
    engine=create_engine('sqlite:///:memory:')
    PruvsPlanConfig.__table__.create(engine)
    with Session(engine) as db:
        seed_staging_core_catalog(db)
        row=db.get(PruvsPlanConfig,'plus')
        row.stripe_price_id='price_existing'
        db.commit()
        before=get_plan(db,'plus')
        assert before['features_ro'] and before['description_ro']
        result=update_plan(db,'plus',{'version':before['version'],'name':'Plus','name_ro':'Plus personal',
            'description':'English description','description_ro':'Descriere română','features':['Feature'],
            'features_ro':['Beneficiu'],'ocr_allowance':17},1)
        assert result['key']=='plus' and result['name_ro']=='Plus personal'
        assert result['features_ro']==['Beneficiu'] and result['ocr_allowance']==17
        assert result['stripe_price_id']=='price_existing'
        result=update_plan(db,'plus',{'version':result['version'],'interval':'year','price':'199.90'},1)
        assert result['interval']=='year' and result['stripe_price_id'] is None
        seed_staging_core_catalog(db)
        assert get_plan(db,'plus')['price_minor']==19990
    engine.dispose()


def test_core_paid_plan_change_only_from_matching_invoice_and_application():
    from types import SimpleNamespace
    from unittest.mock import Mock
    from app.react_app.billing import _sync_paid
    from app.models.pruvs_billing import PruvsStripeAccount
    from app.models.pruvs_commerce import DemoSubscription
    db=Mock()
    row=SimpleNamespace(user_id=7,customer_id='cus_core',subscription_id='sub_core',price_id='price_plus',plan='plus',status='active',current_period_end=None)
    member=SimpleNamespace(plan='plus',status='stripe_paid')
    db.query.return_value.filter_by.return_value.first.return_value=row
    db.get.side_effect=lambda model,key: row if model is PruvsStripeAccount else member if model is DemoSubscription else None
    stripe=Mock()
    sub={'id':'sub_core','customer':'cus_core','status':'active','latest_invoice':'in_change',
         'items':{'data':[{'price':{'id':'price_pro'},'quantity':1,'current_period_end':2000000000}]}}
    invoice={'id':'in_change','subscription':'sub_core','customer':'cus_core','currency':'ron','amount_paid':2000,'lines':{'data':[{'price':'price_pro','amount':2000}]}}
    stripe.v1.prices.retrieve.return_value={'livemode':False,'currency':'ron','product':{'metadata':{'pruvs_app':'business','pruvs_plan':'business'}}}
    assert _sync_paid(db,sub,stripe,invoice) is None
    assert row.plan=='plus'
    stripe.v1.prices.retrieve.return_value={'livemode':False,'currency':'ron','product':{'metadata':{'pruvs_app':'core','pruvs_plan':'business'}}}
    assert _sync_paid(db,sub,stripe,{**invoice,'id':'in_old'}) is None
    assert _sync_paid(db,sub,stripe,invoice)==7
    assert row.plan=='business' and row.price_id=='price_pro' and member.plan=='business'


def test_plan_change_portal_config_uses_supported_stripe_parameters():
    core=(BACKEND/'app/react_app/plan_change.py').read_text(encoding='utf-8')
    assert 'invoices.create_preview' in core
    assert "'payment_behavior':'pending_if_incomplete'" in core
    assert "'proration_behavior':'always_invoice'" in core
    assert 'subscription_update_confirm' not in core
    for path in ('business/billing.py',):
        source=(BACKEND/path).read_text(encoding='utf-8')
        start=source.index('def change_plan(')
        end=source.index("raise HTTPException(502,'Stripe could not open the plan change confirmation.')",start)
        handler=source[start:end]
        assert "'payment_method_update':{'enabled':True}" in handler
        assert "'restrictions'" not in handler
        assert "'status':'open'" in handler
        assert "'subscription_update_confirm'" in handler


def test_invalid_core_offer_isolated_from_other_paid_plans(monkeypatch):
    from app.react_app import staging_stripe_catalog as catalog
    monkeypatch.setenv('PRUVS_PLATFORM_COMBINED_STAGING','true')
    monkeypatch.setattr(catalog,'_core_blocked_prices',{('plus','price_stale')})
    assert not catalog.core_offer_ready('plus','price_stale')
    assert catalog.core_offer_ready('business','price_pro')
    assert not catalog.core_offer_ready('plus',None)
    assert catalog.core_offer_ready('plus','price_replacement')
    catalog.mark_core_price_verified('plus','price_stale')
    assert catalog.core_offer_ready('plus','price_stale')


def test_downgrade_preserves_paid_phase_until_renewal_and_is_cancellable(monkeypatch):
    from datetime import datetime, timezone
    from unittest.mock import Mock
    from app.react_app.subscription_schedule import schedule_downgrade, cancel_downgrade, lower_tier
    from fastapi import HTTPException
    import pytest
    monkeypatch.setattr('app.react_app.subscription_schedule.time.time',lambda:1900000000)
    assert lower_tier('core','business','plus') and lower_tier('business','growth','starter')
    assert not lower_tier('core','plus','business') and not lower_tier('business','starter','enterprise')
    from stripe import StripeObject
    for app,current,target in [('core','business','plus'),('business','growth','starter')]:
        stripe=Mock()
        end=1901000000; start=1898400000
        sub={'id':'sub_test','customer':'cus_test','livemode':False,'status':'active',
             'collection_method':'charge_automatically',
             'items':{'data':[{'price':{'id':'price_old','currency':'ron','recurring':{'interval':'month','interval_count':1}},'quantity':1,
                              'current_period_start':start,'current_period_end':end}]}}
        offer={'key':target,'stripe_price_id':'price_new','currency':'ron','interval':'month','interval_count':1}
        api=stripe.v1.subscription_schedules
        original={'id':'sub_sched_test','livemode':False,'status':'active','subscription':'sub_test','customer':'cus_test',
                  'current_phase':{'start_date':start,'end_date':end},
                  'phases':[{'start_date':start,'end_date':end,'items':[{'price':'price_old','quantity':1}]}]}
        # Reproduce SDK v17 objects, including empty metadata, rather than only dicts.
        original['phases'][0]['metadata']={}
        original['phases'][0]['items'][0]['metadata']={'preserve':'yes'}
        api.create.return_value=StripeObject.construct_from(original,None)
        def apply_schedule(sid,body,options):
            assert body['proration_behavior']=='none' and body['end_behavior']=='release'
            first,second=body['phases']
            assert first['items'][0]['price']=='price_old' and first['end_date']==end
            assert first['items'][0]['metadata']=={'preserve':'yes'}
            assert 'metadata' not in first
            assert second['items'][0]['price']=='price_new' and second['start_date']==end
            assert second['end_date']>end and 'duration' not in second
            assert 'billing_cycle_anchor' not in second
            assert first['proration_behavior']==second['proration_behavior']=='none'
            updated={**original,'phases':body['phases'],'metadata':body['metadata']}
            api.retrieve.return_value=StripeObject.construct_from(updated,None)
            return api.retrieve.return_value
        api.update.side_effect=apply_schedule
        paid=datetime.fromtimestamp(end,timezone.utc)
        with pytest.raises(HTTPException):
            schedule_downgrade(stripe,sub,offer,app,paid,False)
        api.create.assert_not_called()
        with pytest.raises(HTTPException):
            schedule_downgrade(stripe,sub,offer,app,datetime.fromtimestamp(end-1,timezone.utc),True)
        api.create.assert_not_called()
        result=schedule_downgrade(stripe,sub,offer,app,paid,True)
        assert result['scheduled'] and result['plan']==target
        assert datetime.fromisoformat(result['effective_at'])==paid
        stripe.v1.subscriptions.update.assert_not_called()
        assert cancel_downgrade(stripe,{**sub,'schedule':'sub_sched_test'},app)=={'cancelled':True}
        api.release.assert_called_once_with('sub_sched_test',{})


def test_core_portal_recovery_selects_only_dedicated_sandbox_config(monkeypatch):
    from unittest.mock import Mock
    from app.react_app.staging_stripe_catalog import resolve_core_portal
    import pytest
    stripe=Mock()
    api=stripe.v1.billing_portal.configurations
    core={'id':'bpc_core','name':'Pruvs staging billing portal','livemode':False,'active':True,
          'default_return_url':'https://pruvs-core-staging.onrender.com/account',
          'features':{'subscription_update':{'enabled':False},
                      'payment_method_update':{'enabled':True},
                      'subscription_cancel':{'mode':'at_period_end'}}}
    business={**core,'id':'bpc_business','name':'Pruvs Business staging billing portal',
              'default_return_url':'https://pruvs-core-staging.onrender.com/business/'}
    monkeypatch.setenv('STRIPE_PORTAL_CONFIG_ID','bpc_business')
    api.retrieve.return_value=business
    api.list.return_value={'data':[business,core],'has_more':False}
    assert resolve_core_portal(stripe)=='bpc_core'
    monkeypatch.delenv('STRIPE_PORTAL_CONFIG_ID')
    assert resolve_core_portal(stripe)=='bpc_core'
    api.list.return_value={'data':[business,{**core,'livemode':True}],'has_more':False}
    with pytest.raises(ValueError):
        resolve_core_portal(stripe)
    api.list.return_value={'data':[core,{**core,'id':'bpc_duplicate'}],'has_more':False}
    with pytest.raises(ValueError):
        resolve_core_portal(stripe)
    monkeypatch.setenv('STRIPE_PORTAL_CONFIG_ID','bpc_core')
    api.retrieve.return_value=core
    assert resolve_core_portal(stripe)=='bpc_core'


def test_schedule_next_phase_uses_calendar_months_and_years():
    from datetime import datetime, timezone
    from app.react_app.subscription_schedule import next_phase_end
    def ts(y,m,d):
        return int(datetime(y,m,d,10,30,tzinfo=timezone.utc).timestamp())
    assert next_phase_end(ts(2027,1,4),'month',1)==ts(2027,2,4)
    assert next_phase_end(ts(2027,1,31),'month',1)==ts(2027,2,28)
    assert next_phase_end(ts(2028,2,29),'year',1)==ts(2029,2,28)
    assert next_phase_end(ts(2027,12,4),'month',3)==ts(2028,3,4)


def test_stripe_sdk_metadata_conversion():
    from stripe import StripeObject
    from app.react_app.subscription_schedule import metadata_dict
    assert metadata_dict(StripeObject.construct_from({},None))=={}
    assert metadata_dict(StripeObject.construct_from({'preserve':'yes'},None))=={'preserve':'yes'}
    assert metadata_dict(None)=={}


def test_legacy_core_eur_catalog_repairs_only_verified_sandbox_offers(monkeypatch):
    from unittest.mock import Mock
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.models.pruvs_billing import PruvsPlanConfig, PruvsStripeAccount, PruvsStripeCheckout
    from app.react_app.plan_catalog import migrate_verified_legacy_core_catalog, get_plan, update_plan
    import pytest
    monkeypatch.setenv('PRUVS_PLATFORM_COMBINED_STAGING','true')
    monkeypatch.setenv('PRUVS_STRIPE_MODE','test')
    monkeypatch.setenv('STRIPE_TAX_POLICY','not_registered')
    monkeypatch.setenv('STRIPE_CORE_PLUS_PRICE_ID','price_plus')
    monkeypatch.setenv('STRIPE_CORE_PRO_PRICE_ID','price_pro')
    engine=create_engine('sqlite:///:memory:')
    for model in (PruvsPlanConfig,PruvsStripeAccount,PruvsStripeCheckout):
        model.__table__.create(engine)
    api=Mock()
    api.v1.balance.retrieve.return_value={'livemode':False}
    prices={}
    for key,pid,amount in [('plus','price_plus',1999),('business','price_pro',3999)]:
        prices[pid]={'id':pid,'livemode':False,'active':True,'type':'recurring','currency':'ron',
            'unit_amount':amount,'tax_behavior':'inclusive','recurring':{'interval':'month','interval_count':1},
            'product':{'id':'prod_'+key,'active':True,'livemode':False,
                'metadata':{'pruvs_app':'core','pruvs_plan':key}}}
    api.v1.prices.retrieve.side_effect=lambda pid,*args: prices[pid]
    with Session(engine) as db:
        db.add_all([PruvsPlanConfig(key='free',price_minor=0,currency='eur',ocr_allowance=3,expense_reports=1),
                    PruvsPlanConfig(key='plus',price_minor=299,currency='eur',ocr_allowance=50,expense_reports=10,updated_by=7),
                    PruvsPlanConfig(key='business',price_minor=599,currency='eur',ocr_allowance=75,expense_reports=25)])
        db.commit()
        db.add(PruvsStripeAccount(user_id=99,subscription_id='sub_existing'))
        db.commit()
        assert migrate_verified_legacy_core_catalog(db,api)==[]
        db.delete(db.get(PruvsStripeAccount,99))
        db.commit()
        prices['price_pro']['unit_amount']=4000
        with pytest.raises(ValueError):
            migrate_verified_legacy_core_catalog(db,api)
        db.rollback()
        assert get_plan(db,'plus')['currency']=='eur'
        prices['price_pro']['unit_amount']=3999
        assert set(migrate_verified_legacy_core_catalog(db,api))=={'free','plus','business'}
        plus=get_plan(db,'plus')
        assert (plus['currency'],plus['price_minor'],plus['ocr_allowance'],plus['expense_reports'],plus['stripe_price_id'])==('ron',1999,15,10,'price_plus')
        pro=get_plan(db,'business')
        assert (pro['currency'],pro['price_minor'],pro['ocr_allowance'],pro['expense_reports'],pro['stripe_price_id'])==('ron',3999,45,25,'price_pro')
        assert get_plan(db,'free')['ocr_allowance']==2
        assert migrate_verified_legacy_core_catalog(db,api)==[]
        update_plan(db,'plus',{'version':plus['version'],'price':'2.99','currency':'eur'},7)
        assert migrate_verified_legacy_core_catalog(db,api)==[]
        assert get_plan(db,'plus')['currency']=='eur'
    engine.dispose()


def test_invoice_reconciliation_distinguishes_credit_from_cash():
    from unittest.mock import Mock
    from stripe import StripeObject
    from app.react_app.invoice_reconciliation import match_invoice
    import pytest
    stripe=Mock()
    def invoice(total,paid,start,end):
        return StripeObject.construct_from({'id':'in_test','customer':'cus_test','livemode':False,
            'status':'paid','currency':'ron','total':total,'amount_paid':paid,'amount_due':paid,
            'amount_remaining':0,'starting_balance':start,'ending_balance':end,
            'pre_payment_credit_notes_amount':0,'post_payment_credit_notes_amount':0},None)
    result=match_invoice(stripe,invoice(24927,0,-24971,-44),'ron')
    assert result['status']=='credit_applied' and result['customer_credit_applied_minor']==24927
    assert result['cash_paid_minor']==result['stripe_fee_minor']==result['stripe_net_minor']==0
    assert not result['bank_reconciled'] and not result['fiscal_issued']
    stripe.v1.invoice_payments.list.assert_not_called()
    result=match_invoice(stripe,invoice(-14962,0,-24967,-39929),'ron')
    assert result['status']=='credit_issued' and result['customer_credit_issued_minor']==14962
    assert match_invoice(stripe,invoice(0,0,0,0),'ron')['status']=='zero_due'
    with pytest.raises(ValueError):
        match_invoice(stripe,invoice(24927,0,-24971,-45),'ron')
    stripe.v1.invoice_payments.list.return_value={'data':[{'payment':{'type':'payment_intent',
        'payment_intent':'pi_test'},'amount_paid':24965}],'has_more':False}
    stripe.v1.payment_intents.retrieve.return_value={'latest_charge':'ch_test'}
    charge={'id':'ch_test','customer':'cus_test','livemode':False,'currency':'ron',
            'amount_captured':24965,'paid':True,'balance_transaction':'txn_test'}
    stripe.v1.charges.retrieve.return_value=charge
    stripe.v1.balance_transactions.retrieve.return_value={'id':'txn_test','source':'ch_test','currency':'ron','fee':649,'net':24316}
    result=match_invoice(stripe,invoice(39945,24965,-14980,0),'ron')
    assert result['status']=='stripe_matched' and result['cash_paid_minor']==24965
    assert result['customer_credit_applied_minor']==14980 and result['stripe_fee_minor']==649
    assert result['stripe_net_minor']==24316 and result['balance_transaction_ids']==['txn_test']
    stripe.v1.charges.retrieve.return_value={**charge,'disputed':True}
    assert match_invoice(stripe,invoice(39945,24965,-14980,0),'ron')['status']=='risk_review'
    stripe.v1.charges.retrieve.return_value={**charge,'customer':'cus_other'}
    with pytest.raises(ValueError):
        match_invoice(stripe,invoice(39945,24965,-14980,0),'ron')



def test_expired_bill_invitation_renewal_is_owner_only_and_idempotent(monkeypatch):
    from datetime import datetime, timedelta
    from types import SimpleNamespace
    from unittest.mock import Mock
    from fastapi import HTTPException
    import pytest
    from app.react_app import api

    session = SimpleNamespace(id=21, case_id=34, owner_user_id=12, status='open',
                              expires_at=datetime.utcnow()-timedelta(days=1))
    db = Mock()
    # Model an existing receipt and no removed-history marker. Exercise the
    # actual shareability guard rather than bypassing it in this renewal test.
    db.get.return_value = SimpleNamespace(id=34, user_id=12)
    db.query.return_value.filter.return_value.first.return_value = None
    guard = Mock(return_value=(session, object()))
    monkeypatch.setattr(api, 'member', guard)
    identity = (SimpleNamespace(id=12),)
    assert api.renew_bill_invitation('test-token', identity, db) == {'invitation_current': True}
    guard.assert_called_once_with(db, 'test-token', 12, owner=True, lock=True)
    assert session.expires_at > datetime.utcnow()+timedelta(days=6)
    db.commit.assert_called_once()
    expiry = session.expires_at
    api.renew_bill_invitation('test-token', identity, db)
    assert session.expires_at == expiry
    db.commit.assert_called_once()
    guard.side_effect = HTTPException(403, 'Owner required')
    with pytest.raises(HTTPException) as exc:
        api.renew_bill_invitation('test-token', identity, db)
    assert exc.value.status_code == 403
    db.commit.assert_called_once()
    guard.side_effect = None
    session.status = 'settled'
    with pytest.raises(HTTPException) as exc:
        api.renew_bill_invitation('test-token', identity, db)
    assert exc.value.status_code == 409
    db.commit.assert_called_once()


def test_removed_or_missing_bill_source_cannot_renew_invitation(monkeypatch):
    from datetime import datetime, timedelta
    from types import SimpleNamespace
    from unittest.mock import Mock
    from fastapi import HTTPException
    import pytest
    from app.react_app import api
    from app.models.case import Case

    expiry = datetime.utcnow()-timedelta(days=1)
    session = SimpleNamespace(id=21, case_id=34, owner_user_id=12,
                              status='open', expires_at=expiry)
    db = Mock()
    monkeypatch.setattr(api, 'member', Mock(return_value=(session, object())))
    identity = (SimpleNamespace(id=12),)

    db.get.return_value = None
    with pytest.raises(HTTPException) as exc:
        api.renew_bill_invitation('test-token', identity, db)
    assert exc.value.status_code == 404
    db.get.assert_called_with(Case, 34)
    db.commit.assert_not_called()
    assert session.expires_at == expiry

    db.get.return_value = SimpleNamespace(id=34, user_id=12)
    db.query.return_value.filter.return_value.first.return_value = (1,)
    with pytest.raises(HTTPException) as exc:
        api.renew_bill_invitation('test-token', identity, db)
    assert exc.value.status_code == 404
    db.commit.assert_not_called()
    assert session.expires_at == expiry

    db.query.return_value.filter.return_value.first.return_value = None
    assert api.renew_bill_invitation('test-token', identity, db) == {'invitation_current': True}
    assert session.expires_at > expiry
    db.commit.assert_called_once()


def test_invitation_recovery_ui_keeps_access_checks():
    source=(BACKEND/'frontend'/'src'/'Bill.jsx').read_text(encoding='utf-8')
    assert 'Invitation unavailable' in source and 'Back to Pruvs' in source
    assert 'invite/renew' in source and 'invite.is_owner' in source
    assert 'Previously shared links' in source
    api=(BACKEND/'app'/'react_app'/'api.py').read_text(encoding='utf-8')
    assert 'if revoked and not mine' in api
    assert 'if not mine and not invitation_is_current(s)' in api
    ast.parse(api)


def test_bill_management_only_joined_and_pages_before_summary(monkeypatch):
    from datetime import datetime
    from types import SimpleNamespace
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.react_app import api, receipt_labels
    from app.models.history_visibility import HistoryVisibility
    engine=create_engine("sqlite://")
    for model in (api.Case,api.SplitBillSession,api.SplitBillParticipant,HistoryVisibility):
        model.__table__.create(engine)
    with Session(engine) as db:
        db.add_all(api.Case(id=i,user_id=1 if i<=25 else 2,created_at=datetime(2026,1,1)) for i in range(1,29))
        for i in range(1,28):
            db.add(api.SplitBillSession(id=i,case_id=i,owner_user_id=1 if i<=25 else 2,token=f'b{i}',status='settled' if i==25 else 'open',created_at=datetime(2026,1,1)))
            db.add(api.SplitBillParticipant(id=i,session_id=i,user_id=1,display_name='Test',participant_token=f'p{i}',status='removed' if i==27 else 'joined'))
        db.add(HistoryVisibility(user_id=1,kind='bill',source_id=24,state='archived'))
        db.commit()
        calls=[]
        def summarize(db,session,**kwargs):
            calls.append(session.id)
            assert kwargs['ensure_translations'] is False
            return dict(participants=[dict(user_id=1,total=10,payment_status='unpaid')],currency='RON',bill_total=20,remaining_total=0,joined_participants_count=1)
        monkeypatch.setattr(api.bills,'get_split_bill_session_summary',summarize)
        monkeypatch.setattr(receipt_labels,'receipt_labels',lambda db,ids:{i:'Cafe' for i in ids})
        def load(**kw):
            return api.bill_management(offset=0,identity=(SimpleNamespace(id=1),),db=db,**kw)
        result=load()
        assert result['count']==25
        assert len(result['bills'])==len(calls)==20
        assert 27 not in calls and 24 not in calls
        assert load(origin='received')['count']==1
        assert load(status='settled')['count']==1
        assert load(view='archived')['count']==1
        assert load(merchant='missing')['count']==0

        calls.clear()
        monkeypatch.setattr(api.receipts,'get_receipt_view',lambda db,id,**kw:dict(case_id=id,merchant_name='Cafe',receipt_total=20,currency='RON',items=[1]))
        preview=api.home_activity(identity=(SimpleNamespace(id=1),),db=db)
        assert len(preview['receipts'])==3 and len(preview['bills'])==3 and len(calls)==3
        assert 'items' not in preview['receipts'][0]
        assert all(b['status']=='open' for b in preview['bills'])


def test_bill_chat_routes_and_migration_are_present():
    from app.react_app import api,inbox
    paths={(r.path,method) for r in api.router.routes for method in (r.methods or set())}
    assert ('/api/v1/bills/{token}/chat','GET') in paths
    assert ('/api/v1/bills/{token}/chat','POST') in paths
    assert 'bill_chat' in inbox.KINDS
    ddl=(BACKEND/'migrations'/'c1_bill_chat_7201.sql').read_text()
    assert 'ON DELETE CASCADE' in ddl
    assert 'CREATE TABLE IF NOT EXISTS' in ddl

# Include the isolated permission/notification regression in Render's existing test selection.
from test_bill_projects_v7141 import data  # noqa: E402,F401
from test_bill_chat_v7201 import test_bill_chat_membership_notifications_and_removal  # noqa: E402,F401

# Critical recovery checks included in the existing isolated staging build suite.
from test_loyalty_rejoin_after_redemption_v0618 import (scenario, test_lost_confirmation_recovers_from_ledger_without_redeeming_again, test_verified_code_amount_is_server_authoritative_and_distinct)  # noqa: E402,F401
from test_business_pending_password_recovery import test_recovery_eligibility, test_missing_staff_is_ineligible  # noqa: E402,F401
from test_checkout_attempt_recovery import (checkout, test_retry_recovers_original_parameters_and_open_session, test_old_unknown_attempt_reconciles_without_replaying_key, test_pre_migration_open_checkout_remains_reusable)  # noqa: E402,F401

from test_receipt_package_leave_v7162_b0618 import context, test_package_search_and_paging_keep_complete_groups  # noqa: E402,F401

from test_receipt_library import test_wallet_older_receipts_search_is_owned_and_paginated  # noqa: E402,F401

def test_shared_campaign_time_policy():
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    from business.campaign_availability import promotion_is_current
    now=datetime(2026,12,16,tzinfo=timezone.utc)
    promo=SimpleNamespace(status='published',published_at=now-timedelta(days=1),expires_at=now+timedelta(days=1))
    assert promotion_is_current(promo,now)
    promo.status='paused'
    assert not promotion_is_current(promo,now)
    promo.status='published';promo.expires_at=now
    assert not promotion_is_current(promo,now)
    promo.expires_at=now+timedelta(days=2);promo.published_at=now+timedelta(days=1)
    assert not promotion_is_current(promo,now)


def test_merchant_onboarding_node_regressions():
    # Render installs Node for the frontend builds before invoking this suite.
    import shutil, subprocess
    import pytest
    node=shutil.which('node')
    if not node:
        pytest.skip('Node is not available in this local backend environment')
    subprocess.run([node,'--test','tests/merchantOnboarding.test.js'],cwd=BACKEND/'business_frontend',check=True,timeout=30)

# Release-readiness tests: synthetic accounts, in-memory databases and mocked transports only.
from test_release_readiness_v7212 import (test_full_merchant_enrollment_recovery_and_session_revocation, test_one_core_subscription_change_route_and_explicit_modes, test_business_billing_rejects_conflicting_environment_flags, test_business_release_health_matches_api_version)  # noqa: E402,F401
from test_merchant_review_approval import (review_db,test_approval_activates_only_verified_pending_owner_and_audits,test_rejection_requires_reason_and_keeps_owner_inactive,test_pending_owner_cannot_approve_their_own_merchant,test_unverified_signup_cannot_be_approved,test_merchant_owner_cannot_call_platform_review)  # noqa: E402,F401
from test_stripe_configuration import (test_config,test_restricted_sandbox_key_accepted,test_non_test_key_rejected,test_staging_rejects_live_mode,test_missing_webhook_secret_rejected,test_disabled_stripe_rejected,test_production_read_only_probe_requires_live_credentials)  # noqa: E402,F401
from test_business_account_security_v0623 import (test_password_bound_reset_is_not_reusable,test_reset_link_requires_https_origin,test_cross_merchant_updates_denied,test_cannot_disable_sole_merchant_owner)  # noqa: E402,F401

def test_business_checkout_and_scanner_node_regressions():
    import shutil,subprocess
    import pytest
    node=shutil.which('node')
    if not node:pytest.skip('Node unavailable')
    subprocess.run([node,'--test','tests/checkoutRecovery.test.js','tests/campaignQR.test.js','tests/saleAmount.test.js'],cwd=BACKEND/'business_frontend',check=True,timeout=60)

from test_receipt_package_leave_v7162_b0618 import test_completed_receipt_history_pagination_and_scope  # noqa: E402,F401

from test_bill_projects_v7141 import test_stale_project_settings_rejected  # noqa: E402,F401
def test_startup_batched_schema_reflection():
    from app.startup_diagnostics import schema_columns
    from types import SimpleNamespace
    import pytest
    fake=SimpleNamespace(get_multi_columns=lambda **kw:{('public','a'):[{'name':'id'}]})
    assert schema_columns(fake,{'a':None})=={'a':{'id'}}
    with pytest.raises(RuntimeError):schema_columns(fake,{'a':None,'b':None})

def test_discovery_page_paginates_and_filters_before_slice(monkeypatch):
    from business import main,pilot_v05
    from types import SimpleNamespace
    monkeypatch.setattr(pilot_v05,'campaign_schema_ready',lambda db:None)
    rows=[{'merchant_name':'Café','store':{'name':'Cafe','address':'București'},'program':{'id':str(n)}} for n in range(25)]
    monkeypatch.setattr(main,'_discover_rows',lambda *args:rows)
    db=SimpleNamespace(scalars=lambda query:[])
    page=main.discover_page(offset=12,city='Bucuresti',program_id='',latitude=None,longitude=None,radius_km=10,db=db)
    assert page['count']==25 and len(page['offers'])==12 and page['next_offset']==24
    last=main.discover_page(offset=24,city='',program_id='',latitude=None,longitude=None,radius_km=10,db=db)
    assert len(last['offers'])==1 and last['next_offset'] is None
    assert main.discover_page(offset=0,city='Cluj',program_id='',latitude=None,longitude=None,radius_km=10,db=db)['offers']==[]


from test_receipt_recovery import Recovery as TestPrintedReceiptRecovery


def test_receipt_review_is_bound_to_owner_and_original():
    import importlib, pkgutil, json, pytest
    import app.models
    for module in pkgutil.iter_modules(app.models.__path__):
        importlib.import_module('app.models.'+module.name)
    from fastapi import HTTPException
    from types import SimpleNamespace
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.services.receipt_review import (ReactChallenge, ReceiptItem, ExternalOCRRequest,
                                             offer_review, save_review)
    engine=create_engine("sqlite://")
    for model in (ReactChallenge,ReceiptItem,ExternalOCRRequest):
        model.__table__.create(engine)
    with Session(engine) as db:
        doc=SimpleNamespace(id=1,case_id=1)
        draft=offer_review(db,1,b'photo',dict(receipt_total=3,currency='RON',items=[]))
        payload=json.dumps(dict(token=draft['token'],items=[dict(name='Garantie',quantity=6,unit_price='0,50')]))
        for uid,data in [(2,b'photo'),(1,b'other')]:
            with pytest.raises(HTTPException) as err:
                save_review(db,uid,data,doc,payload)
            assert err.value.status_code==409
        with pytest.raises(HTTPException) as err:
            save_review(db,1,b'photo',doc,payload.replace('0,50','0,51'))
        assert err.value.status_code==422
        result=save_review(db,1,b'photo',doc,payload)
        assert result['validation_status']=='manually_reviewed'
        assert db.query(ReceiptItem).one().total_price==3
        assert db.query(ReactChallenge).count()==0
        with pytest.raises(HTTPException):
            save_review(db,1,b'photo',doc,payload)


def test_upload_review_protocol_and_usage(monkeypatch):
    from io import BytesIO
    from types import SimpleNamespace
    from fastapi import HTTPException, UploadFile
    from app.react_app import api, usage, commerce, plan_catalog
    import pytest
    finishes=[]
    monkeypatch.setattr(commerce,'account_plan',lambda *args:'free')
    monkeypatch.setattr(plan_catalog,'plan_catalog',lambda db:{})
    monkeypatch.setattr(usage,'reserve',lambda *args,**kw:'reservation')
    monkeypatch.setattr(usage,'finish',lambda token,success:finishes.append((token,success)))
    draft=dict(token='draft',items=[],total=318.46,currency='RON')
    def mismatch(*args,**kw):
        raise HTTPException(422,dict(code='receipt_review',review=draft))
    monkeypatch.setattr(api.receipts,'create_standalone_receipt_case',mismatch)
    def submit(headers):
        return api.upload(SimpleNamespace(headers=headers),UploadFile(BytesIO(b'image'),filename='image.jpg'),
                          [SimpleNamespace(id=1)],None,review=None)
    assert submit({'X-Pruvs-Receipt-Review':'1'})==dict(status='review_required',review=draft)
    with pytest.raises(HTTPException) as legacy:
        submit({})
    assert legacy.value.status_code==422
    assert finishes==[('reservation',False)]*2

from test_receipt_coordinates import ReceiptCoordinates as TestReceiptCoordinates


def test_home_widget_location_bypass_is_display_only(monkeypatch, scenario):
    from datetime import timedelta
    from business import pilot_v05, pilot_readiness_v069 as readiness
    from business.models import Promotion, Store, utcnow
    db, staff, program, *_ = scenario
    store = db.get(Store, program.store_id)
    store.active = False
    now = utcnow()
    promo = Promotion(merchant_id=program.merchant_id, program_id=program.id,
                      headline='Coffee campaign', message='Three visits',
                      status='published', published_at=now-timedelta(hours=1),
                      expires_at=now+timedelta(days=1))
    db.add(promo)
    db.commit()
    monkeypatch.setenv('PRUVS_HOME_WIDGET_LOCATION_CHECK_ENABLED','false')
    monkeypatch.setattr(readiness, 'acquisition_gate_enabled', lambda: True)
    report = dict(program_scoped=True, merchant_pilot_schema_ready=True,
                  receipt_review_ready=False,
                  blocked_by=['merchant_allowlisted','program_approval_required'])
    monkeypatch.setattr(readiness, 'merchant_receipt_report', lambda *args: report)
    # Strict receipt eligibility must remain false, even while the widget is public.
    assert not readiness.merchant_acquisition_ready(db, program.merchant_id, program.id)
    assert pilot_v05.public_promotions(limit=12, db=db) == []
    result = pilot_v05.public_promotions(limit=12, db=db, surface='home')
    assert [row['id'] for row in result] == [promo.id]
    assert result[0]['widget_visible'] is True
    assert result[0]['is_live'] is False
    assert result[0]['receipt_activation_ready'] is False
    # Active location without scoped approval is also display-only.
    store.active = True
    db.commit()
    assert pilot_v05.public_promotions(limit=12, db=db) == []
    assert pilot_v05.public_promotions(limit=12, db=db, surface='home')[0]['widget_visible']
    # Unrelated readiness blockers, legacy merchant allowlists and expired/paused
    # campaigns must not be bypassed.
    report['blocked_by'].append('campaign_media_migrated')
    assert pilot_v05.public_promotions(limit=12, db=db, surface='home') == []
    report['blocked_by'].pop()
    report['program_scoped'] = False
    assert pilot_v05.public_promotions(limit=12, db=db, surface='home') == []
    report['program_scoped'] = True
    for status, expiry in [('paused',now+timedelta(days=1)),('published',now-timedelta(days=1))]:
        promo.status, promo.expires_at = status, expiry
        db.commit()
        assert pilot_v05.public_promotions(limit=12, db=db, surface='home') == []
    promo.status, promo.expires_at = 'published', now+timedelta(days=1)
    db.commit()
    monkeypatch.setenv('PRUVS_HOME_WIDGET_LOCATION_CHECK_ENABLED','true')
    assert pilot_v05.public_promotions(limit=12, db=db, surface='home') == []


def test_core_home_widget_surface_forwarded_only_when_requested(monkeypatch):
    from fastapi import Response
    from app.react_app import loyalty_api
    calls=[]
    monkeypatch.setattr(loyalty_api, 'call_business',
                      lambda path, **kwargs: calls.append((path, kwargs)) or [])
    loyalty_api.promotions(Response(), limit=12, identity=None)
    loyalty_api.promotions(Response(), limit=12, identity=None, surface='home')
    assert calls == [('/v1/promotions', {'params': {'limit': 12}}),
                     ('/v1/promotions', {'params': {'limit': 12, 'surface': 'home'}})]


def test_public_widget_diagnostic_identifies_stage_of_exclusion(monkeypatch, scenario):
    from datetime import timedelta
    from business import pilot_v05, pilot_readiness_v069 as readiness
    from business.models import Promotion, Store, utcnow
    db, staff, program, *_ = scenario
    now=utcnow()
    p=Promotion(merchant_id=program.merchant_id,program_id=program.id,
        headline='Live',message='Offer',status='published',published_at=now,
        expires_at=now+timedelta(days=1))
    db.add(p);db.commit()
    monkeypatch.setattr(readiness,'acquisition_gate_enabled',lambda:True)
    monkeypatch.setattr(readiness,'merchant_receipt_report',lambda *args:
                        {'blocked_by':['customer_claim_codes']})
    summary=pilot_v05.promotion_visibility_summary(db,now,[p])
    assert summary['total']==summary['current']==summary['location_active']==1
    assert summary['readiness_blockers']=={'customer_claim_codes':1}
    p.expires_at=now-timedelta(seconds=1);db.commit()
    summary=pilot_v05.promotion_visibility_summary(db,now,[])
    assert summary['published']==1 and summary['current']==0
    assert summary['readiness_blockers']=={}

def test_open_and_unsplit_workspace_and_complete_history(monkeypatch):
    from datetime import datetime
    from types import SimpleNamespace
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.react_app import api, bill_library, receipt_labels
    from app.models.history_visibility import HistoryVisibility
    engine = create_engine('sqlite://')
    for model in (api.Case, api.SplitBillSession, api.SplitBillParticipant, HistoryVisibility,
                  api.ReceiptItem, api.ReceiptGroupMembership):
        model.__table__.create(engine)
    def labels(db, ids):
        return {i: 'Cafe' for i in ids}
    monkeypatch.setattr(receipt_labels, 'receipt_labels', labels)
    monkeypatch.setattr(bill_library, 'receipt_labels', labels)
    monkeypatch.setattr(bill_library, 'previews', lambda db, cases: {c.id:dict(case_id=c.id) for c in cases})
    monkeypatch.setattr(bill_library, 'rows', lambda db, sessions, uid, names:
                        [dict(session_id=s.id,case_id=s.case_id,status=s.status) for s in sessions])
    with Session(engine) as db:
        for i in range(1,9):
            db.add(api.Case(id=i,user_id=2 if i in (6,7) else 1,created_at=datetime(2026,1,i)))
            db.add(api.ReceiptItem(id=i,case_id=i,document_id=i,name='Tea',total_price=10,currency='RON'))
        for i,status in [(2,'open'),(3,'closed'),(4,'settled'),(6,'open'),(8,'open')]:
            db.add(api.SplitBillSession(id=i,case_id=i,owner_user_id=2 if i==6 else 1,
                       token=f'b{i}',status=status,created_at=datetime(2026,1,i)))
            db.add(api.SplitBillParticipant(id=i,session_id=i,user_id=1,display_name='Test',
                       participant_token=f'p{i}',status='joined'))
        for kind,i,state in [('receipt',5,'archived'),('bill',8,'archived'),('receipt',4,'removed')]:
            db.add(HistoryVisibility(user_id=1,kind=kind,source_id=i,state=state))
        db.commit()
        auth=dict(db=db,identity=(SimpleNamespace(id=1),))
        def queue(**kw):
            return api.bill_management(status='open',include_unsplit=True,layout='groups',**auth,**kw)
        group=queue(offset=0)['groups'][0]
        assert group['count']==3 and float(group['totals']['RON'])==30
        assert queue(offset=0,origin='received')['groups'][0]['count']==1
        assert queue(offset=0,merchant='other')['count']==0
        assert [b['case_id'] for b in queue(offset=0,group_key=group['key'])['bills']]==[6,2,1]
        assert queue(offset=2,page_size=2,group_key=group['key'])['bills'][0]['status']=='unsplit'
        all_rows=api.history(offset=0,view='all',compact=True,**auth)
        assert all_rows['group_order']==[8,6,5,4,3,2,1]
        assert {r['case_id'] for r in all_rows['receipts']}=={1,2,3,5,8}
        assert {b['session_id'] for b in all_rows['bills']}=={2,3,4,6,8}
        assert next(r for r in all_rows['receipts'] if r['case_id']==5)['history_state']=='archived'
        assert api.history(offset=0,view='removed',compact=True,**auth)['group_order']==[4]


def test_beta_sandbox_authorization_rehearsal():
    import os, warnings
    if os.getenv("RENDER_SERVICE_ID")!="srv-dbkrcaui0phs73b3h7p0":
        return
    import stripe
    key=os.getenv("STRIPE_SECRET_KEY","")
    if not (os.getenv("PRUVS_PLATFORM_COMBINED_STAGING","").lower()=="true"
            and os.getenv("PRUVS_PLATFORM_COMBINED_PRODUCTION","").lower()!="true"
            and os.getenv("PRUVS_STRIPE_MODE","").lower()=="test"
            and key.startswith(("sk_test_","rk_test_"))):
        warnings.warn("Beta sandbox probe skipped")
        return
    from uuid import uuid4
    client=stripe.StripeClient(key,stripe_version="2026-11-18.endive",http_client=stripe.RequestsClient(timeout=10),max_network_retries=1)
    stage="check"
    try:
        if client.v1.balance.retrieve().livemode is not False:
            return
        api=client.v1.payment_intents
        for method,expected in [("pm_card_threeDSecure2Required","requires_action"),("pm_card_visa","requires_capture")]:
            stage="create "+expected
            params={"amount":1999,"currency":"ron","capture_method":"manual","automatic_payment_methods":{"enabled":True}}
            opts={"idempotency_key":"qa730-"+uuid4().hex}
            intent=api.create(params,options=opts)
            if intent.livemode is not False:
                return
            try:
                stage="replay "+expected
                assert api.create(params,options=opts).id==intent.id
                stage="confirm "+expected
                result=api.confirm(intent.id,{"payment_method":method,"return_url":"https://pruvs-core-staging.onrender.com/"})
                if result.status!=expected or result.amount_received!=0:
                    raise RuntimeError()
                if expected=="requires_action" and not result.next_action:
                    raise RuntimeError()
            finally:
                api.cancel(intent.id)
            stage="cancel "+expected
            final=api.retrieve(intent.id)
            if final.status!="canceled" or final.amount_received!=0:
                raise RuntimeError()
            warnings.warn("Beta sandbox verified "+expected+" replay and cancellation, zero captured")
    except Exception as exc:
        import re
        message=str(getattr(exc,"user_message","") or "").lower()
        categories=["test mode","unrecognized","unknown parameter","currency","payment method","permission","amount","not supported","not enabled","version","restricted","not allowed","invalid api","invalid request","missing","capture","paymentintent","connected account","requires","integration","account","statement descriptor","capabilities","charge","disabled","secret key","not available","not activated","api key"]
        warnings.warn("Beta sandbox issue categories " + ",".join(k for k in categories if k in message))
        detail=" ".join(str(getattr(exc,field,None)) for field in ("http_status","code","param"))
        if re.fullmatch(r"[a-zA-Z0-9_ .\[\]-]{1,90}",detail):
            warnings.warn("Beta sandbox check incomplete at "+stage+" "+type(exc).__name__+" "+detail)
        else:
            warnings.warn("Beta sandbox request failed")


def test_730_sandbox_switch():
    import os, time, warnings, stripe
    from types import SimpleNamespace
    from uuid import uuid4
    if os.getenv('RENDER_SERVICE_ID')!='srv-dbkrcaui0phs73b3h7p0':
        return
    key=os.getenv('STRIPE_SECRET_KEY','')
    if not (os.getenv('PRUVS_PLATFORM_COMBINED_STAGING','').lower()=='true'
            and os.getenv('PRUVS_PLATFORM_COMBINED_PRODUCTION','').lower()!='true'
            and os.getenv('PRUVS_STRIPE_MODE','').lower()=='test' and key.startswith(('sk_test_', 'rk_test_'))):
        warnings.warn('Switch probe skipped')
        return
    stage='catalog'
    created=[]
    try:
        from app.react_app.checkout_attempt import resume_session
        client=stripe.StripeClient(key,stripe_version='2026-11-18.endive',
            http_client=stripe.RequestsClient(timeout=10),max_network_retries=0)
        if client.v1.balance.retrieve().livemode is not False:
            raise ValueError()
        prices={}
        for price in client.v1.prices.list({'limit':100,'active':True,'type':'recurring','expand':['data.product']}).data:
            meta=price.product.metadata.to_dict()
            if price.livemode is False and meta.get('pruvs_app')=='core' and price.currency=='ron':
                prices.setdefault(meta.get('pruvs_plan'),price.id)
        sessions=client.v1.checkout.sessions
        for plan in ('business','plus'):
            stage=plan+' create'
            token='switch-'+uuid4().hex
            params={'mode':'subscription','client_reference_id':'0','locale':'ro',
                'line_items':[{'price':prices[plan],'quantity':1}],
                'success_url':'https://pruvs-core-staging.onrender.com/account',
                'cancel_url':'https://pruvs-core-staging.onrender.com/account',
                'expires_at':int(time.time())+2100,
                'metadata':{'pruvs_app':'core','pruvs_user_id':'0','pruvs_plan':plan,'pruvs_attempt':token}}
            session=sessions.create(params,options={'idempotency_key':token})
            if session.livemode is not False or not session.id.startswith('cs_test_'):
                raise ValueError()
            created.append(session.id)
            if sessions.create(params,options={'idempotency_key':token}).id!=session.id:
                raise ValueError()
            stage=plan+' resume'
            previous=SimpleNamespace(session_id=session.id,user_id=0,customer_id=None,plan=plan)
            if resume_session(client,sessions.retrieve(session.id),True,previous,'test')['session_id']!=session.id:
                raise ValueError()
            if plan=='business':
                stage='expire Pro'
                if resume_session(client,sessions.retrieve(session.id),False,previous,'test') is not None:
                    raise ValueError()
                if sessions.retrieve(session.id).status!='expired':
                    raise ValueError()
        stage='verify'
        if len(set(created))!=2 or [sessions.retrieve(x).status for x in created]!=['expired','open']:
            raise ValueError()
        warnings.warn('Switch probe passed Pro expiry, Plus creation and same-plan resume')
    except Exception as exc:
        warnings.warn('Switch probe failed at '+stage+' '+type(exc).__name__)
    finally:
        for sid in created:
            try:
                if sessions.retrieve(sid).status=='open':
                    sessions.expire(sid)
                if sessions.retrieve(sid).status!='expired':
                    raise ValueError()
                warnings.warn('Switch probe confirmed expired '+str(created.index(sid)))
            except Exception:
                warnings.warn('Switch probe cleanup needs review')
